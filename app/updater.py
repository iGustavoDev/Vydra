"""Atualização do motor yt-dlp sem reinstalar o app.

Baixa o zipapp oficial "yt-dlp" da última release no GitHub para %APPDATA%/Vydra/engine
e, no próximo início, ele é carregado antes do yt-dlp embutido (ver engine.py).
"""
import json
import urllib.request
import zipfile

from . import engine, paths

API = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
UA = {"User-Agent": "Vydra-desktop"}


def _get(url: str, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 — URL fixa do GitHub


def _norm(v: str) -> tuple:
    return tuple(int(x) for x in v.replace("-", ".").split(".") if x.isdigit())


def check() -> dict:
    with _get(API) as r:
        data = json.load(r)
    latest = data.get("tag_name", "").lstrip("v")
    current = engine.version()
    return {
        "current": current,
        "latest": latest,
        "update_available": bool(latest) and _norm(latest) > _norm(current),
        "source": engine.engine_source(),
    }


def update() -> dict:
    with _get(API) as r:
        data = json.load(r)
    asset = next((a for a in data.get("assets", []) if a.get("name") == "yt-dlp"), None)
    if not asset:
        raise RuntimeError("Arquivo do yt-dlp não encontrado na release.")
    tmp = paths.ENGINE_DIR / "yt-dlp.zip.download"
    with _get(asset["browser_download_url"], timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    # Validação: precisa ser um zip com o pacote yt_dlp dentro.
    with zipfile.ZipFile(tmp) as z:
        if "yt_dlp/__init__.py" not in z.namelist():
            tmp.unlink(missing_ok=True)
            raise RuntimeError("Download inválido do yt-dlp.")
    tmp.replace(engine.ENGINE_ZIP)
    return {"installed": data.get("tag_name", "").lstrip("v"), "restart_required": True}


def reset():
    engine.ENGINE_ZIP.unlink(missing_ok=True)
