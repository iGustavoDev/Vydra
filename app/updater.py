"""Atualização do motor yt-dlp sem reinstalar o app.

Baixa o zipapp oficial "yt-dlp" da última release no GitHub. Como o motor em uso não pode
ser trocado com o app aberto, o download vai para engine/yt-dlp.next.zip e é aplicado na
próxima abertura (ver engine.py). Ao abrir, auto_update() faz isso sozinho, no máximo uma
vez por dia, se a opção "Atualizar o motor automaticamente" estiver ligada.
"""
import json
import logging
import time
import urllib.request

from . import engine, paths, settings

log = logging.getLogger(__name__)

API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
UA = {"User-Agent": "Vydra-desktop"}
STATE_FILE = paths.ENGINE_DIR / "auto_update.json"
AUTO_INTERVAL = 24 * 3600  # segundos entre verificações automáticas


def _get(url: str, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 — URL fixa do GitHub


def _latest() -> dict:
    with _get(API) as r:
        return json.load(r)


def check(release: dict | None = None) -> dict:
    data = release or _latest()
    latest = data.get("tag_name", "").lstrip("v")
    current = engine.version()
    pending = engine.pending_version()
    newest_local = max(engine.vtuple(current), engine.vtuple(pending))
    return {
        "current": current,
        "latest": latest,
        "pending": pending,  # já baixada, vale na próxima abertura
        "update_available": bool(latest) and engine.vtuple(latest) > newest_local,
        "source": engine.engine_source(),
    }


def update(release: dict | None = None) -> dict:
    data = release or _latest()
    asset = next((a for a in data.get("assets", []) if a.get("name") == "yt-dlp"), None)
    if not asset:
        raise RuntimeError("Arquivo do yt-dlp não encontrado na release.")
    tmp = paths.ENGINE_DIR / "yt-dlp.zip.download"
    with _get(asset["browser_download_url"], timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    # Validação: precisa ser um zip do yt-dlp com versão legível.
    version = engine.zip_version(tmp)
    if not version:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("Download inválido do yt-dlp.")
    tmp.replace(engine.PENDING_ZIP)
    engine.RESET_FLAG.unlink(missing_ok=True)  # baixar de novo cancela um "voltar ao embutido"
    log.info("motor %s baixado; vale na próxima abertura", version)
    return {"installed": version, "restart_required": True}


def auto_update() -> dict | None:
    """Verifica e baixa o motor novo em segundo plano. Devolve a versão baixada, ou None.

    Roda no máximo uma vez a cada AUTO_INTERVAL (o horário fica em engine/auto_update.json),
    para não consultar o GitHub a cada abertura.
    """
    if not settings.load().get("auto_update_engine", True):
        return None
    try:
        last = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("last_check", 0)
    except (OSError, ValueError):
        last = 0
    if time.time() - last < AUTO_INTERVAL:
        return None
    # Grava antes de verificar: se o GitHub estiver fora, tenta de novo só amanhã.
    STATE_FILE.write_text(json.dumps({"last_check": time.time()}), encoding="utf-8")
    try:
        release = _latest()
        info = check(release)
        if not info["update_available"]:
            return None
        return update(release)
    except Exception as e:  # noqa: BLE001 — sem internet etc.: fica para a próxima
        log.warning("atualização automática do motor falhou: %s", e)
        return None


def reset():
    """Volta ao motor embutido na próxima abertura (o zip em uso não pode sumir com o app aberto)."""
    engine.PENDING_ZIP.unlink(missing_ok=True)
    if engine.ENGINE_ZIP.exists():
        engine.RESET_FLAG.write_text("", encoding="utf-8")
