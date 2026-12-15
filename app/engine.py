"""Carrega o yt-dlp (versão atualizada pelo app, se houver) e localiza ffmpeg / runtime JS."""
import shutil
import sys
from pathlib import Path

from . import paths

ENGINE_ZIP = paths.ENGINE_DIR / "yt-dlp.zip"

# Se o usuário atualizou o motor pelo app, ele tem prioridade sobre o embutido.
if ENGINE_ZIP.exists() and str(ENGINE_ZIP) not in sys.path:
    sys.path.insert(0, str(ENGINE_ZIP))

try:
    import yt_dlp  # noqa: E402
except Exception:  # zip corrompido: volta ao embutido
    if str(ENGINE_ZIP) in sys.path:
        sys.path.remove(str(ENGINE_ZIP))
    for mod in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
        del sys.modules[mod]
    import yt_dlp  # noqa: E402


def version() -> str:
    return yt_dlp.version.__version__


def engine_source() -> str:
    file = getattr(yt_dlp, "__file__", "") or ""
    return "atualizado" if str(ENGINE_ZIP) in file else "embutido"


def _find_bin(name: str) -> str | None:
    for d in paths.BIN_DIRS:
        p = d / f"{name}.exe"
        if p.exists():
            return str(p)
    return shutil.which(name)


def ffmpeg_location() -> str | None:
    exe = _find_bin("ffmpeg")
    return str(Path(exe).parent) if exe else None


def js_runtimes() -> dict:
    """Runtime JavaScript para resolver os desafios do YouTube (deno preferido, node como alternativa)."""
    deno = _find_bin("deno")
    if deno:
        return {"deno": {"path": deno}}
    node = _find_bin("node")
    if node:
        return {"node": {"path": node}}
    return {}


def ejs_available() -> bool:
    try:
        import yt_dlp_ejs  # noqa: F401
        return True
    except Exception:
        return False


def base_opts() -> dict:
    """Opções comuns a toda chamada do yt-dlp."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "windowsfilenames": True,
        "socket_timeout": 30,
        "retries": 10,
        "fragment_retries": 10,
    }
    ff = ffmpeg_location()
    if ff:
        opts["ffmpeg_location"] = ff
    rt = js_runtimes()
    if rt:
        opts["js_runtimes"] = rt
    # Usa o pacote yt-dlp-ejs embutido; se ele não existir ou não for compatível com a versão
    # do motor (ex.: após atualizar), o yt-dlp busca o script resolvedor no GitHub oficial.
    opts["remote_components"] = ["ejs:github"]
    return opts
