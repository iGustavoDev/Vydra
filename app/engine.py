"""Carrega o yt-dlp (versão atualizada pelo app, se for mais nova) e localiza ffmpeg / runtime JS.

Há duas cópias possíveis do yt-dlp:
- a embutida, que vem dentro do Vydra (atualizada a cada versão do app);
- a baixada pelo app (yt-dlp.zip em %APPDATA%/Vydra/engine), oficial do GitHub do yt-dlp.
Ao abrir, usa a mais nova das duas e apaga a baixada se ela tiver ficado para trás.
Uma atualização baixada com o app aberto vai para yt-dlp.next.zip e só substitui o
yt-dlp.zip na abertura seguinte: trocar o zip em uso quebraria imports feitos depois.
"""
import importlib.metadata
import logging
import re
import shutil
import sys
import zipfile
from pathlib import Path

from . import paths

log = logging.getLogger(__name__)

ENGINE_ZIP = paths.ENGINE_DIR / "yt-dlp.zip"
PENDING_ZIP = paths.ENGINE_DIR / "yt-dlp.next.zip"
RESET_FLAG = paths.ENGINE_DIR / "reset"  # "voltar ao motor embutido" pedido com o app aberto


def vtuple(v: str | None) -> tuple:
    """'2026.12.12' / '2026.12.12.123456' → tupla comparável (vazia se não der para ler)."""
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def zip_version(path: Path) -> str | None:
    """Versão do yt-dlp dentro de um zip oficial (None se não for um zip válido do yt-dlp)."""
    try:
        with zipfile.ZipFile(path) as z:
            if "yt_dlp/__init__.py" not in z.namelist():
                return None
            m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", z.read("yt_dlp/version.py").decode("utf-8", "replace"))
            return m.group(1) if m else None
    except (OSError, zipfile.BadZipFile, KeyError):
        return None


def _embedded_version() -> str | None:
    try:
        return importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        return None


def _select_engine():
    """Aplica a atualização pendente e decide se o yt-dlp baixado entra no sys.path."""
    if RESET_FLAG.exists():
        for f in (ENGINE_ZIP, PENDING_ZIP, RESET_FLAG):
            f.unlink(missing_ok=True)
        log.info("voltando ao motor embutido")
        return
    if PENDING_ZIP.exists():
        if zip_version(PENDING_ZIP):
            try:
                PENDING_ZIP.replace(ENGINE_ZIP)
                log.info("motor atualizado aplicado: %s", zip_version(ENGINE_ZIP))
            except OSError:
                log.warning("não foi possível aplicar o motor pendente", exc_info=True)
        else:
            PENDING_ZIP.unlink(missing_ok=True)
    if not ENGINE_ZIP.exists():
        return
    downloaded, embedded = zip_version(ENGINE_ZIP), _embedded_version()
    if downloaded and (not embedded or vtuple(downloaded) > vtuple(embedded)):
        if str(ENGINE_ZIP) not in sys.path:
            sys.path.insert(0, str(ENGINE_ZIP))
        return
    # Corrompido, ou mais velho que o embutido (o app foi atualizado depois): não serve mais.
    log.info("motor baixado (%s) descartado; usando o embutido (%s)", downloaded, embedded)
    try:
        ENGINE_ZIP.unlink()
    except OSError:
        pass


_select_engine()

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


def pending_version() -> str | None:
    """Versão já baixada que passa a valer na próxima abertura (None se não houver)."""
    return zip_version(PENDING_ZIP) if PENDING_ZIP.exists() else None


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
