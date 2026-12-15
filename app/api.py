"""Métodos expostos ao JavaScript via pywebview (window.pywebview.api.*).

Atenção: o pywebview expõe todo atributo público; por isso o estado interno usa prefixo "_".
"""
import logging
import os
import threading

import webview

from . import engine, events, extractor, history, paths, selfupdate, settings, updater, winutil
from .queue_manager import QueueManager

log = logging.getLogger(__name__)


def _ok(data=None):
    return {"ok": True, "data": data}


def _err(e):
    return {"ok": False, "error": str(e)}


class Api:
    def __init__(self):
        self._queue = QueueManager()
        self._window = None

    def _bind(self, window):
        self._window = window
        self._queue.window_title = window.title

    # ---------------------------------------------------------- estado
    def get_state(self):
        return _ok({
            "settings": settings.load(),
            "jobs": self._queue.list(),
            "version": engine.version(),
            "app_version": selfupdate.current_version(),
            "update_result": selfupdate.pop_result(),
            "engine_source": engine.engine_source(),
            "engine_pending": engine.pending_version(),
            "ffmpeg": engine.ffmpeg_location(),
            "js_runtime": next(iter(engine.js_runtimes()), None),
            "data_dir": str(paths.DATA_DIR),
        })

    # ---------------------------------------------------------- análise
    def analyze(self, url):
        try:
            return _ok(extractor.analyze(url))
        except ValueError as e:
            return _err(e)
        except Exception as e:  # noqa: BLE001
            log.exception("analyze falhou")
            return _err(e)

    # ---------------------------------------------------------- fila
    def enqueue(self, items, opts):
        try:
            return _ok(self._queue.add(items or [], opts or {}))
        except ValueError as e:
            return _err(e)

    def cancel(self, job_id):
        self._queue.cancel(int(job_id))
        return _ok()

    def pause(self, job_id):
        self._queue.pause(int(job_id))
        return _ok()

    def resume(self, job_id):
        self._queue.resume(int(job_id))
        return _ok()

    def remove(self, job_id):
        self._queue.remove(int(job_id))
        return _ok()

    def clear_finished(self):
        self._queue.clear_finished()
        return _ok()

    def cancel_all(self):
        self._queue.cancel_all()
        return _ok()

    # ---------------------------------------------------------- arquivos
    def open_file(self, path):
        if not path or not os.path.exists(path):
            return _err("Arquivo não encontrado (foi movido ou apagado?).")
        winutil.open_path(path)
        return _ok()

    def reveal(self, path):
        winutil.reveal(path or settings.load()["download_dir"])
        return _ok()

    def open_download_dir(self):
        d = settings.load()["download_dir"]
        os.makedirs(d, exist_ok=True)
        winutil.open_path(d)
        return _ok()

    def choose_folder(self):
        if not self._window:
            return _err("Janela indisponível.")
        start = settings.load()["download_dir"]
        res = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start)
        if not res:
            return _ok(None)
        return _ok(res[0] if isinstance(res, (list, tuple)) else res)

    def read_clipboard(self):
        try:
            return _ok(winutil.read_clipboard())
        except Exception:  # noqa: BLE001
            return _ok("")

    # ---------------------------------------------------------- configurações
    def save_settings(self, values):
        try:
            return _ok(settings.save(values or {}))
        except Exception as e:  # noqa: BLE001
            return _err(e)

    def reset_settings(self):
        try:
            paths.SETTINGS_FILE.unlink(missing_ok=True)
            return _ok(settings.load())
        except Exception as e:  # noqa: BLE001
            return _err(e)

    def clear_archive(self):
        paths.ARCHIVE_FILE.unlink(missing_ok=True)
        return _ok()

    # ---------------------------------------------------------- histórico
    def history(self, query=""):
        return _ok(history.list_entries(query or ""))

    def history_delete(self, entry_id):
        history.delete(int(entry_id))
        return _ok()

    def history_clear(self):
        history.clear()
        return _ok()

    # ---------------------------------------------------------- motor
    def check_update(self):
        try:
            return _ok(updater.check())
        except Exception as e:  # noqa: BLE001
            return _err(f"Não foi possível verificar: {e}")

    def update_engine(self):
        try:
            return _ok(updater.update())
        except Exception as e:  # noqa: BLE001
            return _err(f"Falha ao atualizar: {e}")

    def auto_update_engine(self):
        """Chamado pela interface logo depois de abrir; roda em segundo plano (thread do pywebview)."""
        return _ok(updater.auto_update())

    def reset_engine(self):
        updater.reset()
        return _ok()

    # ---------------------------------------------------------- atualização do app
    def check_app_update(self):
        try:
            return _ok(selfupdate.check())
        except Exception as e:  # noqa: BLE001
            log.warning("verificação de atualização falhou: %s", e)
            return _err(f"Não foi possível verificar: {e}")

    def download_app_update(self):
        if self._queue.has_active():
            return _err("Há downloads em andamento. Espere terminar ou cancele antes de atualizar.")
        def progress(stage, done, total):
            events.emit("app_update", {"stage": stage, "done": done, "total": total},
                        key="app_update", throttle=stage == "download")
        try:
            return _ok(selfupdate.download(progress))
        except Exception as e:  # noqa: BLE001
            log.exception("download da atualização falhou")
            return _err(f"Falha ao baixar a atualização: {e}")

    def install_app_update(self, version):
        if self._queue.has_active():
            return _err("Há downloads em andamento. Espere terminar ou cancele antes de atualizar.")
        try:
            selfupdate.install(str(version))
        except Exception as e:  # noqa: BLE001
            log.exception("instalação da atualização falhou")
            return _err(f"Falha ao instalar: {e}")
        # Fecha a janela logo depois de responder ao JS; o script assume a partir daí.
        threading.Timer(0.6, lambda: self._window and self._window.destroy()).start()
        return _ok()

    def open_releases_page(self, url=None):
        os.startfile(url if str(url or "").startswith("https://github.com/") else selfupdate.RELEASES_URL)  # noqa: S606
        return _ok()

    def open_logs(self):
        winutil.open_path(str(paths.LOG_DIR))
        return _ok()

    # ---------------------------------------------------------- janela
    def confirm_close(self):
        return self._queue.has_active()
