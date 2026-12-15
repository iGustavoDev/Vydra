"""Fila de downloads com execução paralela, progresso em tempo real, pausa e cancelamento."""
from __future__ import annotations

import itertools
import logging
import os
import shutil
import threading
import time
from dataclasses import asdict, dataclass, field

from . import events, history, options, paths, settings, winutil
from .engine import yt_dlp
from .errors import friendly_error

log = logging.getLogger(__name__)
DownloadCancelled = yt_dlp.utils.DownloadCancelled

PP_STAGES = {
    "SponsorBlock": "Consultando SponsorBlock",
    "ModifyChapters": "Removendo segmentos",
    "FFmpegMerger": "Juntando áudio e vídeo",
    "Merger": "Juntando áudio e vídeo",
    "FFmpegExtractAudio": "Convertendo áudio",
    "ExtractAudio": "Convertendo áudio",
    "FFmpegVideoRemuxer": "Convertendo contêiner",
    "VideoRemuxer": "Convertendo contêiner",
    "FFmpegEmbedSubtitle": "Incorporando legendas",
    "EmbedSubtitle": "Incorporando legendas",
    "FFmpegSubtitlesConvertor": "Convertendo legendas",
    "SubtitlesConvertor": "Convertendo legendas",
    "FFmpegThumbnailsConvertor": "Preparando capa",
    "ThumbnailsConvertor": "Preparando capa",
    "EmbedThumbnail": "Incorporando capa",
    "FFmpegMetadata": "Gravando metadados",
    "Metadata": "Gravando metadados",
    "FFmpegConcat": "Finalizando",
    "MoveFiles": "Finalizando",
}

ACTIVE = ("downloading", "processing", "starting")
FINISHED = ("done", "error", "canceled", "skipped")


@dataclass
class Job:
    id: int
    url: str
    title: str
    opts: dict
    video_id: str | None = None
    channel: str | None = None
    thumbnail: str | None = None
    duration: float | None = None
    playlist_title: str | None = None
    playlist_index: int | None = None
    playlist_count: int | None = None
    status: str = "queued"     # queued|starting|downloading|processing|paused|canceled|error|done|skipped
    stage: str = "Na fila"
    progress: float | None = 0.0
    downloaded: int = 0
    total: int | None = None
    speed: float | None = None
    eta: int | None = None
    part: str | None = None
    filepath: str | None = None
    filesize: int | None = None
    error: str | None = None
    warning: str | None = None
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    _flag: str | None = None          # "cancel" | "pause"
    _tmpfiles: set = field(default_factory=set)
    _formats: list = field(default_factory=list)
    _stem: str | None = None

    def public(self) -> dict:
        return {k: v for k, v in asdict(self).items() if not k.startswith("_") and k != "opts"} | {
            "mode": self.opts.get("mode", "video"),
            "summary": describe(self.opts),
        }


def describe(o: dict) -> str:
    if o.get("mode") == "audio":
        f = o.get("audio_format", "mp3").upper()
        q = o.get("audio_quality")
        s = f"{f} {q} kbps" if f in ("MP3", "M4A", "OPUS") and q else f
    else:
        q = o.get("quality", "best")
        s = f"{o.get('container', 'mp4').upper()} {'melhor' if q == 'best' else q + 'p'}"
        if o.get("video_only"):
            s += " (sem áudio)"
    extras = []
    if o.get("clip_start") or o.get("clip_end"):
        extras.append(f"trecho {o.get('clip_start') or '0:00'}–{o.get('clip_end') or 'fim'}")
    if o.get("sponsorblock") in ("remove", "mark"):
        extras.append("SponsorBlock")
    if o.get("subtitles") and o.get("mode") != "audio":
        extras.append("legendas")
    return " · ".join([s] + extras)


class FormatsInfoPP(yt_dlp.postprocessor.PostProcessor):
    """Roda antes do download (when='before_dl') só para registrar os formatos escolhidos e o nome temporário."""

    def __init__(self, job: Job):
        super().__init__()
        self._job = job

    def run(self, info):
        self._job._formats = info.get("requested_formats") or []
        try:
            temp = self._downloader.prepare_filename(info, "temp")
            self._job._stem = os.path.splitext(temp)[0]
        except Exception:  # noqa: BLE001
            pass
        return [], info


class _JobLogger:
    """Recebe as mensagens do yt-dlp; guarda erros para exibir ao usuário."""

    def __init__(self, job_id: int):
        self.job_id = job_id
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        self.warnings.append(msg)
        log.info("job %s aviso: %s", self.job_id, msg)

    def error(self, msg):
        self.errors.append(msg)
        log.warning("job %s erro: %s", self.job_id, msg)


class QueueManager:
    def __init__(self):
        self._jobs: dict[int, Job] = {}
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._running = 0
        self._completed_since_idle = 0
        self._failed_since_idle = 0
        self.window_title = "Vydra"

    # ------------------------------------------------------------- API
    def list(self) -> list[dict]:
        with self._lock:
            return [j.public() for j in self._jobs.values()]

    def add(self, items: list[dict], opts: dict) -> list[int]:
        # Valida as opções uma vez antes de enfileirar (ex.: tempo de corte inválido).
        options.build_args(opts, settings.load(), in_playlist=False)
        ids = []
        with self._lock:
            for it in items:
                if not it.get("url"):
                    continue
                job = Job(
                    id=next(self._ids), url=it["url"], title=it.get("title") or it["url"],
                    opts=dict(opts), video_id=it.get("id") or it.get("video_id"),
                    channel=it.get("channel"), thumbnail=it.get("thumbnail"),
                    duration=it.get("duration"), playlist_title=it.get("playlist_title"),
                    playlist_index=it.get("playlist_index"), playlist_count=it.get("playlist_count"),
                )
                self._jobs[job.id] = job
                ids.append(job.id)
                self._emit(job)
        self._pump()
        return ids

    def cancel(self, job_id: int):
        self._signal(job_id, "cancel")

    def pause(self, job_id: int):
        self._signal(job_id, "pause")

    def resume(self, job_id: int):
        with self._lock:
            job = self._jobs.get(job_id)
            if job and job.status in ("paused", "error", "canceled"):
                job.status, job.stage, job.error, job._flag = "queued", "Na fila", None, None
                job.speed = job.eta = None
                self._emit(job)
        self._pump()

    retry = resume

    def remove(self, job_id: int):
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.status in ACTIVE:
                job._flag = "cancel-remove"
                return
            if job.status == "paused":
                self._cleanup(job)
            del self._jobs[job_id]
        events.emit("job_removed", {"id": job_id})

    def clear_finished(self):
        with self._lock:
            for jid in [j.id for j in self._jobs.values() if j.status in FINISHED]:
                del self._jobs[jid]
                events.emit("job_removed", {"id": jid})

    def cancel_all(self):
        with self._lock:
            for j in self._jobs.values():
                if j.status in ACTIVE or j.status == "queued":
                    self._signal(j.id, "cancel")

    def has_active(self) -> bool:
        with self._lock:
            return any(j.status in ACTIVE or j.status == "queued" for j in self._jobs.values())

    # ------------------------------------------------------- internos
    def _signal(self, job_id: int, flag: str):
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.status == "queued":
                job.status = "paused" if flag == "pause" else "canceled"
                job.stage = "Pausado" if flag == "pause" else "Cancelado"
                self._emit(job)
            elif job.status in ACTIVE:
                job._flag = flag
                job.stage = "Pausando…" if flag == "pause" else "Cancelando…"
                self._emit(job)
            elif job.status == "paused" and flag == "cancel":
                self._cleanup(job)
                job.status, job.stage = "canceled", "Cancelado"
                self._emit(job)
        self._check_idle()

    def _emit(self, job: Job, throttle: bool = False):
        events.emit("job", job.public(), key=f"job{job.id}", throttle=throttle)

    def _pump(self):
        with self._lock:
            limit = int(settings.load().get("concurrent", 2))
            while self._running < limit:
                job = next((j for j in self._jobs.values() if j.status == "queued"), None)
                if not job:
                    break
                job.status, job.stage = "starting", "Preparando…"
                self._running += 1
                self._emit(job)
                threading.Thread(target=self._worker, args=(job,), daemon=True, name=f"job-{job.id}").start()

    def _worker(self, job: Job):
        try:
            self._run(job)
        except Exception:  # noqa: BLE001 — segurança extra, _run já trata
            log.exception("erro inesperado no job %s", job.id)
            job.status, job.error, job.stage = "error", "Erro inesperado (veja o log).", "Erro"
        finally:
            with self._lock:
                self._running -= 1
                job.finished_at = time.time() if job.status in FINISHED else None
                if job.status == "done":
                    self._completed_since_idle += 1
                elif job.status == "error":
                    self._failed_since_idle += 1
                removed = job._flag == "cancel-remove"
                if removed:
                    self._jobs.pop(job.id, None)
            if removed:
                events.emit("job_removed", {"id": job.id})
            else:
                self._emit(job)
            self._pump()
            self._check_idle()

    def _check_idle(self):
        with self._lock:
            if self.has_active():
                return
            done, failed = self._completed_since_idle, self._failed_since_idle
            self._completed_since_idle = self._failed_since_idle = 0
        if not done and not failed:
            return
        msg = f"{done} download(s) concluído(s)" + (f", {failed} com erro" if failed else "")
        events.emit("queue_idle", {"done": done, "failed": failed, "message": msg})
        if settings.load().get("notify", True):
            winutil.flash_window(self.window_title)
            winutil.toast("Downloads finalizados", msg)

    @staticmethod
    def _temp_dir(job: Job) -> str:
        """Pasta temporária própria de cada download: dois downloads do mesmo vídeo não colidem."""
        return str(paths.DATA_DIR / "tmp" / f"job-{int(job.created_at)}-{job.id}")

    def _cleanup(self, job: Job):
        shutil.rmtree(self._temp_dir(job), ignore_errors=True)
        job._tmpfiles.clear()

    # ------------------------------------------------------- download
    def _progress_hook(self, job: Job, d: dict):
        if job._flag:
            raise DownloadCancelled("pausado" if job._flag == "pause" else "cancelado")
        info = d.get("info_dict") or {}
        for key in ("tmpfilename", "filename"):
            if d.get(key):
                job._tmpfiles.add(d[key])
        req = job._formats or []
        nparts = len(req) if len(req) > 1 else 1
        idx = next((i for i, f in enumerate(req) if f.get("format_id") == info.get("format_id")), 0) if nparts > 1 else 0
        kind = ""
        if nparts > 1:
            fmt = req[idx]
            kind = "áudio" if fmt.get("vcodec") == "none" else "vídeo"
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            frac = None
            if total:
                frac = min(1.0, done / total)
            elif d.get("fragment_count"):
                frac = (d.get("fragment_index") or 0) / d["fragment_count"]
            if frac is not None:
                if nparts > 1:
                    sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in req]
                    weights = [s / sum(sizes) for s in sizes] if all(sizes) else [1 / nparts] * nparts
                    frac = sum(weights[:idx]) + weights[idx] * frac
                job.progress = round(frac * 100, 1)
            else:
                job.progress = None
            job.status = "downloading"
            job.downloaded, job.total = int(done), int(total) if total else None
            job.speed, job.eta = d.get("speed"), d.get("eta")
            job.stage = f"Baixando {kind}".strip() if kind else "Baixando"
            job.part = f"{idx + 1}/{nparts}" if nparts > 1 else None
            self._emit(job, throttle=True)
        elif d["status"] == "finished":
            job.speed = job.eta = None
            if nparts == 1 or idx == nparts - 1:
                job.progress = 100.0
            self._emit(job)

    def _pp_hook(self, job: Job, d: dict):
        if job._flag == "cancel" or job._flag == "cancel-remove":
            raise DownloadCancelled("cancelado")
        name = d.get("postprocessor") or ""
        if name == "FormatsInfo":
            return
        if d.get("status") == "started":
            job.status = "processing"
            job.stage = PP_STAGES.get(name, "Processando")
            job.speed = job.eta = None
            self._emit(job)
        info = d.get("info_dict") or {}
        if d.get("status") == "finished" and info.get("filepath"):
            job.filepath = info["filepath"]

    def _run(self, job: Job):
        st = settings.load()
        in_playlist = bool(job.playlist_title)
        try:
            opts = options.build_opts(job.opts, st, in_playlist, self._temp_dir(job))
        except ValueError as e:
            job.status, job.stage, job.error = "error", "Erro", str(e)
            return
        opts["progress_hooks"] = [lambda d: self._progress_hook(job, d)]
        opts["postprocessor_hooks"] = [lambda d: self._pp_hook(job, d)]
        logger = _JobLogger(job.id)
        opts["logger"] = logger
        job.filepath = job.warning = None
        job.stage = "Lendo informações…"
        self._emit(job)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.add_post_processor(FormatsInfoPP(job), when="before_dl")
                ie = ydl.extract_info(job.url, download=False, process=False)
                if ie is None:
                    if logger.errors:
                        raise yt_dlp.utils.DownloadError(logger.errors[-1])
                    if opts.get("download_archive"):
                        job.status, job.stage, job.progress = "skipped", "Já baixado antes (arquivo de registro)", 100.0
                        return
                    raise yt_dlp.utils.DownloadError("Não foi possível ler o vídeo.")
                if job._flag:
                    raise DownloadCancelled(job._flag)
                job.title = ie.get("title") or job.title
                job.video_id = ie.get("id") or job.video_id
                job.channel = ie.get("channel") or ie.get("uploader") or job.channel
                job.duration = ie.get("duration") or job.duration
                if in_playlist:
                    ie["playlist_title"] = ie["playlist"] = job.playlist_title
                    ie["playlist_index"] = job.playlist_index or 1
                    ie["n_entries"] = job.playlist_count
                    if job.opts.get("mode") == "audio":
                        ie.setdefault("album", job.playlist_title)
                        ie.setdefault("track_number", job.playlist_index)
                if job.opts.get("mode") == "audio":
                    ie.setdefault("artist", ie.get("uploader") or ie.get("channel"))
                info = ydl.process_ie_result(ie, download=True)
                if opts.get("download_archive") and not job.filepath and ydl.in_download_archive(info or ie) \
                        and job.progress in (0, 0.0, None):
                    job.status, job.stage, job.progress = "skipped", "Já baixado antes (arquivo de registro)", 100.0
                    return
                downloads = (info or {}).get("requested_downloads") or []
                if downloads and downloads[-1].get("filepath"):
                    job.filepath = downloads[-1]["filepath"]
                if logger.errors:
                    raise yt_dlp.utils.DownloadError(logger.errors[-1])
                if any("subtitles" in w for w in logger.warnings):
                    job.warning = "Algumas legendas não puderam ser baixadas (o YouTube limitou as requisições)."
        except DownloadCancelled:
            if job._flag == "pause":
                job.status, job.stage, job.speed, job.eta = "paused", "Pausado", None, None
            else:
                self._cleanup(job)
                job.status, job.stage, job.progress = "canceled", "Cancelado", 0.0
            job._flag = None if job._flag == "pause" else job._flag
            return
        except Exception as e:  # noqa: BLE001
            log.warning("job %s falhou: %s", job.id, e)
            job.status, job.stage, job.error = "error", "Erro", friendly_error(e)
            return

        if job.filepath and os.path.exists(job.filepath):
            job.filesize = os.path.getsize(job.filepath)
        job.status, job.stage, job.progress = "done", "Concluído", 100.0
        job.speed = job.eta = None
        self._cleanup(job)  # em caso de erro a pasta fica, para "tentar de novo" continuar de onde parou
        try:
            history.add({
                "video_id": job.video_id, "url": job.url, "title": job.title, "channel": job.channel,
                "thumbnail": job.thumbnail, "duration": job.duration, "filepath": job.filepath,
                "mode": job.opts.get("mode", "video"), "options": job.opts | {"summary": describe(job.opts)},
                "filesize": job.filesize,
            })
            events.emit("history_changed", {})
        except Exception:
            log.exception("falha ao gravar histórico")
