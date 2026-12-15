"""Configurações persistidas em %APPDATA%/Vydra/settings.json."""
import json
import threading

from . import paths

DEFAULTS = {
    "download_dir": paths.default_download_dir(),
    "filename_template": "%(title)s",
    "subfolder_playlist": True,
    "subfolder_channel": False,
    "default_mode": "video",          # video | audio
    "default_video_quality": "best",  # best | 2160 | 1440 | 1080 | 720 | 480 | 360
    "default_container": "mp4",       # mp4 | mkv
    "default_audio_format": "mp3",    # mp3 | m4a | opus | flac | wav
    "default_audio_quality": "320",
    "concurrent": 2,
    "rate_limit": "",                 # ex.: "5M" (vazio = sem limite)
    "use_archive": False,
    "embed_thumbnail": True,
    "embed_metadata": True,
    "embed_chapters": True,
    "subtitles": False,
    "subtitle_langs": "pt,en",
    "subtitle_auto": True,
    "subtitle_mode": "embed",         # embed | file
    "sponsorblock": "off",            # off | remove | mark
    "sponsorblock_categories": ["sponsor", "selfpromo", "interaction"],
    "theme": "system",                # system | light | dark
    "notify": True,
    "watch_clipboard": True,
    "auto_check_updates": True,       # procura versão nova do Vydra ao abrir
    "auto_update_engine": True,       # baixa sozinho o yt-dlp novo (vale na abertura seguinte)
}

_lock = threading.Lock()


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        with open(paths.SETTINGS_FILE, encoding="utf-8") as f:
            stored = json.load(f)
        data.update({k: v for k, v in stored.items() if k in DEFAULTS})
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return data


def save(values: dict) -> dict:
    with _lock:
        data = load()
        data.update({k: v for k, v in values.items() if k in DEFAULTS})
        try:
            data["concurrent"] = max(1, min(4, int(data["concurrent"])))
        except (TypeError, ValueError):
            data["concurrent"] = DEFAULTS["concurrent"]
        tmp = paths.SETTINGS_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(paths.SETTINGS_FILE)
        return data
