"""Converte as escolhas feitas na interface em opções do yt-dlp.

As opções são montadas como argumentos de linha de comando e convertidas por
yt_dlp.parse_options(). Assim cada recurso usa exatamente o mesmo caminho testado da CLI.
"""
import re

from . import engine, paths
from .engine import yt_dlp

VIDEO_HEIGHTS = ["2160", "1440", "1080", "720", "480", "360", "240", "144"]
AUDIO_FORMATS = {"mp3", "m4a", "opus", "flac", "wav"}
SB_CATEGORIES = {"sponsor", "intro", "outro", "selfpromo", "preview", "filler", "interaction", "music_offtopic"}


def parse_time(value) -> float | None:
    """'1:02:03', '02:03', '93' ou '93.5' → segundos."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if not re.fullmatch(r"\d+(?::\d{1,2}){0,2}(?:\.\d+)?", s):
        raise ValueError(f"Tempo inválido: {s!r}. Use mm:ss ou hh:mm:ss.")
    total = 0.0
    for part in s.split(":"):
        total = total * 60 + float(part)
    return total


def _fmt_time(sec: float) -> str:
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


REGIONAL = {
    "pt": ["pt-BR", "pt-PT"], "en": ["en-US", "en-GB"], "es": ["es-419", "es-ES", "es-MX"],
    "fr": ["fr-FR", "fr-CA"], "zh": ["zh-Hans", "zh-Hant", "zh-CN", "zh-TW"], "de": ["de-DE"],
}


def _sub_langs(langs: str) -> str:
    """Lista explícita de códigos (sem regex), para não puxar dezenas de traduções automáticas como 'en-de'."""
    out: list[str] = []
    for lang in re.split(r"[,\s;]+", langs or ""):
        lang = lang.strip()
        if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]+)?", lang):
            continue
        if "-" in lang:
            out.append(lang)
        else:
            out += [lang, f"{lang}-orig", *REGIONAL.get(lang.lower(), [])]
    return ",".join(dict.fromkeys(out)) or "pt,pt-BR,pt-orig,en,en-US,en-orig"


def build_args(o: dict, settings: dict, in_playlist: bool, temp_dir: str | None = None) -> list[str]:
    mode = o.get("mode", "video")
    args: list[str] = ["--ignore-config", "--no-playlist"]

    # ---------- formato ----------
    if mode == "audio":
        afmt = o.get("audio_format", "mp3")
        if afmt not in AUDIO_FORMATS:
            afmt = "mp3"
        args += ["-f", "ba/b", "-x", "--audio-format", afmt]
        if afmt in ("mp3", "m4a", "opus"):
            q = str(o.get("audio_quality", "320"))
            args += ["--audio-quality", f"{q}K" if q.isdigit() else "0"]
        if afmt == "m4a":
            args += ["-S", "acodec:aac"]
        elif afmt == "opus":
            args += ["-S", "acodec:opus"]
    else:
        container = o.get("container", "mp4")
        if container not in ("mp4", "mkv"):
            container = "mp4"
        q = str(o.get("quality", "best"))
        video_only = bool(o.get("video_only"))
        limited = q in VIDEO_HEIGHTS
        # O limite de qualidade vai na ordenação: "res" usa o lado menor da imagem, então um vídeo
        # vertical 1080×1920 conta como 1080p. Sites sem áudio separado (ex.: TikTok) caem em "b".
        fmt = "bv*/b" if video_only else "bv*+ba/b"
        sort = [f"res:{q}" if limited else "res"]
        if container == "mp4":
            sort += ["vcodec:h264", "acodec:aac"]
        args += ["-f", fmt, "-S", ",".join(sort), "--merge-output-format", container]
        if video_only:
            args += ["--remux-video", container]

    # ---------- legendas (só vídeo) ----------
    if mode == "video" and o.get("subtitles"):
        args += ["--sub-langs", _sub_langs(o.get("subtitle_langs", "pt,en"))]
        if o.get("subtitle_auto", True):
            args += ["--write-auto-subs"]
        if o.get("subtitle_mode", "embed") == "embed":
            args += ["--embed-subs"]  # writesubtitles é ligado em build_opts (sem manter os arquivos)
        else:
            args += ["--write-subs", "--convert-subs", "srt"]

    # ---------- metadados ----------
    can_thumb = not (mode == "audio" and o.get("audio_format") == "wav")
    if o.get("embed_thumbnail", True) and can_thumb:
        args += ["--embed-thumbnail", "--convert-thumbnails", "jpg"]
    if o.get("embed_metadata", True):
        args += ["--embed-metadata"]
    if o.get("embed_chapters", True):
        args += ["--embed-chapters"]

    # ---------- trecho ----------
    start = parse_time(o.get("clip_start"))
    end = parse_time(o.get("clip_end"))
    clip_suffix = ""
    if start is not None or end is not None:
        s = start or 0.0
        e_txt = "inf" if end is None else str(end)
        if end is not None and end <= s:
            raise ValueError("O fim do trecho precisa ser depois do início.")
        args += ["--download-sections", f"*{s}-{e_txt}", "--force-keyframes-at-cuts"]
        clip_suffix = f" [{_fmt_time(s)}-{_fmt_time(end) if end is not None else 'fim'}]"

    # ---------- SponsorBlock ----------
    sb = o.get("sponsorblock", "off")
    if sb in ("remove", "mark"):
        cats = [c for c in o.get("sponsorblock_categories") or [] if c in SB_CATEGORIES] or ["sponsor"]
        args += [f"--sponsorblock-{sb}", ",".join(cats)]

    # ---------- rede / arquivo ----------
    rate = str(settings.get("rate_limit") or "").strip()
    if re.fullmatch(r"\d+(\.\d+)?[KkMm]?", rate):
        args += ["-r", rate]
    if settings.get("use_archive"):
        args += ["--download-archive", str(paths.ARCHIVE_FILE)]

    # ---------- caminho e nome ----------
    parts = []
    if settings.get("subfolder_channel"):
        parts.append("%(uploader,channel|Desconhecido)s")
    if in_playlist and settings.get("subfolder_playlist", True):
        parts.append("%(playlist_title,playlist|Playlist)s")
    name = (settings.get("filename_template") or "%(title)s").strip()
    name = name.replace("/", "_").replace("\\", "_")
    if name.endswith(".%(ext)s"):
        name = name[: -len(".%(ext)s")]
    if in_playlist and o.get("number_playlist", True):
        name = "%(playlist_index)03d - " + name
    clip_suffix = clip_suffix.replace("%", "%%")
    parts.append(f"{name}{clip_suffix}.%(ext)s")
    args += ["-P", settings.get("download_dir") or paths.default_download_dir(),
             "-P", f"temp:{temp_dir or paths.DATA_DIR / 'tmp'}",
             "-o", "/".join(parts)]
    return args


def build_opts(o: dict, settings: dict, in_playlist: bool, temp_dir: str | None = None) -> dict:
    args = build_args(o, settings, in_playlist, temp_dir)
    parsed = yt_dlp.parse_options(args)
    opts = parsed.ydl_opts
    if o.get("mode", "video") == "video" and o.get("subtitles") and o.get("subtitle_mode", "embed") == "embed":
        # Baixa legendas manuais + automáticas e apaga os arquivos depois de embutir.
        opts["writesubtitles"] = True
        for pp in opts.get("postprocessors", []):
            if pp.get("key") == "FFmpegEmbedSubtitle":
                pp["already_have_subtitle"] = False
    opts.update(engine.base_opts())
    opts["noplaylist"] = True
    # Falhas secundárias (ex.: uma legenda bloqueada) viram aviso em vez de derrubar o download.
    # Erros reais são capturados pelo logger do job (queue_manager).
    opts["ignoreerrors"] = True
    opts["sleep_interval_subtitles"] = 1
    return opts
