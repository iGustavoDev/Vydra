"""Caminhos usados pelo app (dados do usuário, recursos embutidos, binários)."""
import os
import sys
from pathlib import Path

APP_NAME = "Vydra"
LEGACY_NAMES = ["YTDownload"]  # nomes antigos da pasta de dados, migrados na primeira abertura

FROZEN = getattr(sys, "frozen", False)

# Pasta onde ficam os recursos (web/, assets/). No .exe é a pasta extraída pelo PyInstaller.
if FROZEN:
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    EXE_DIR = Path(sys.executable).parent
else:
    RESOURCE_DIR = Path(__file__).resolve().parent.parent
    EXE_DIR = RESOURCE_DIR

WEB_DIR = RESOURCE_DIR / "web"
ASSETS_DIR = RESOURCE_DIR / "assets"

# Binários embutidos (ffmpeg, ffprobe, deno) — ao lado do .exe ou dentro do pacote.
BIN_DIRS = [EXE_DIR / "bin", RESOURCE_DIR / "bin"]

_APPDATA = Path(os.environ.get("APPDATA", Path.home()))
DATA_DIR = _APPDATA / APP_NAME

# Migração: se só existe a pasta do nome antigo, ela é renomeada (configurações, histórico, motor…).
if not DATA_DIR.exists():
    for _old in LEGACY_NAMES:
        _old_dir = _APPDATA / _old
        if _old_dir.is_dir():
            try:
                _old_dir.rename(DATA_DIR)
            except OSError:  # pasta em uso (ex.: versão antiga aberta): começa do zero sem apagar nada
                pass
            break

ENGINE_DIR = DATA_DIR / "engine"
LOG_DIR = DATA_DIR / "logs"
SETTINGS_FILE = DATA_DIR / "settings.json"
HISTORY_DB = DATA_DIR / "history.db"
ARCHIVE_FILE = DATA_DIR / "archive.txt"

for _d in (DATA_DIR, ENGINE_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def default_download_dir() -> str:
    downloads = Path.home() / "Downloads"
    return str(downloads if downloads.exists() else Path.home())
