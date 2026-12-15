"""Vydra — baixador de vídeos para Windows (yt-dlp + pywebview)."""
import logging
import logging.handlers
import os
import sys

from app import paths


def setup_logging():
    handler = logging.handlers.RotatingFileHandler(
        paths.LOG_DIR / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if not paths.FROZEN:
        root.addHandler(logging.StreamHandler(sys.stdout))


def clean_temp(max_age_days=7):
    """Remove sobras antigas da pasta temporária (downloads interrompidos há muito tempo)."""
    import time
    tmp = paths.DATA_DIR / "tmp"
    if not tmp.is_dir():
        return
    limit = time.time() - max_age_days * 86400
    for p in sorted(tmp.rglob("*"), key=lambda x: len(x.parts), reverse=True):
        try:
            if p.is_file() and p.stat().st_mtime < limit:
                p.unlink()
            elif p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        except OSError:
            pass


def unblock_bundled_dlls():
    """Remove a marca "baixado da internet" (Mark of the Web) das DLLs do próprio pacote.

    Ao extrair pelo Explorer um .zip baixado no navegador, o Windows marca todos os arquivos.
    O .NET Framework recusa carregar DLLs marcadas, e a janela (pywebview → pythonnet →
    Python.Runtime.dll) não abre. O Python em si não liga para a marca, então dá tempo de
    removê-la aqui, antes de importar o webview.
    """
    if not paths.FROZEN:
        return
    removed = 0
    for dll in paths.RESOURCE_DIR.rglob("*.dll"):
        try:
            os.remove(f"{dll}:Zone.Identifier")
            removed += 1
        except OSError:  # sem marca (o caso normal) ou sem permissão
            pass
    if removed:
        logging.getLogger(__name__).info("marca de internet removida de %d DLLs", removed)


def selftest(out_dir: str, url: str = "https://www.youtube.com/watch?v=jNQXAC9IVRw") -> int:
    """Diagnóstico sem janela: analisa e baixa um vídeo em MP3. Uso: Vydra.exe --selftest <pasta> [link]"""
    import json
    import time
    from pathlib import Path

    from app import engine, events, extractor, history, settings
    from app.queue_manager import QueueManager

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = {"yt_dlp": engine.version(), "engine": engine.engine_source(),
              "ffmpeg": engine.ffmpeg_location(), "js_runtime": engine.js_runtimes()}
    try:
        info = extractor.analyze(url)
        report["analyze"] = {"title": info["title"], "heights": info["heights"]}
        base = settings.load
        settings.load = lambda: base() | {"download_dir": str(out), "use_archive": False, "notify": False}
        history.add = lambda entry: None  # o teste não entra no histórico
        events.bind(None)
        q = QueueManager()
        q.add([{"url": info["url"], "title": info["title"]}], {"mode": "audio", "audio_format": "mp3", "audio_quality": "128"})
        t0 = time.time()
        while q.has_active() and time.time() - t0 < 180:
            time.sleep(0.5)
        job = q.list()[0]
        report["download"] = {k: job[k] for k in ("status", "error", "filepath", "filesize")}
    except Exception as e:  # noqa: BLE001
        report["exception"] = repr(e)
    (out / "selftest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if report.get("download", {}).get("status") == "done" else 1


def main():
    setup_logging()
    clean_temp()
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(*sys.argv[2:4]))
    unblock_bundled_dlls()
    import webview

    from app import events, history
    from app.api import Api

    history.init()
    api = Api()
    debug = os.environ.get("VYDRA_DEBUG") == "1"
    # Porta de depuração do WebView2 (DevTools Protocol), para testes automatizados da interface.
    if os.environ.get("VYDRA_DEBUG_PORT", "").isdigit():
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(os.environ["VYDRA_DEBUG_PORT"])

    window = webview.create_window(
        "Vydra",
        url=str(paths.WEB_DIR / "index.html"),
        js_api=api,
        width=1200,  # tamanho ao sair do modo maximizado
        height=800,
        min_size=(820, 580),
        maximized=True,
        background_color="#1f1f1e",
        text_select=False,
    )
    api._bind(window)
    events.bind(window)

    def on_closing():
        if api.confirm_close():
            ok = window.create_confirmation_dialog(
                "Downloads em andamento",
                "Há downloads em andamento. Fechar mesmo assim? Eles serão interrompidos.")
            if not ok:
                return False
            api.cancel_all()
        return True

    window.events.closing += on_closing
    icon = paths.ASSETS_DIR / "icon.ico"
    webview.start(debug=debug, icon=str(icon) if icon.exists() else None,
                  storage_path=str(paths.DATA_DIR / "webview"))


if __name__ == "__main__":
    main()
