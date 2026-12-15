"""Análise de links: vídeo, playlist ou canal → dados resumidos para a interface."""
import re
from urllib.parse import parse_qs, urlparse

from . import engine
from .engine import yt_dlp
from .errors import friendly_error

YT_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com", "music.youtube.com")


def is_youtube(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in YT_HOSTS)


def normalize_url(url: str) -> str:
    url = (url or "").strip().strip("<>\"'")
    if not url:
        raise ValueError("Cole o link de um vídeo.")
    if not re.match(r"^https?://", url, re.I):
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):  # só o ID de um vídeo do YouTube
            return f"https://www.youtube.com/watch?v={url}"
        url = "https://" + url
    if not urlparse(url).hostname or "." not in urlparse(url).hostname:
        raise ValueError("Isso não parece ser um link válido.")
    if not is_youtube(url):
        return url  # qualquer outro site: o yt-dlp decide se é suportado
    # YouTube: canal sem aba → aba de vídeos
    m = re.match(r"^(https?://(?:www\.|m\.)?youtube\.com/(?:@[^/?#]+|c/[^/?#]+|channel/[^/?#]+|user/[^/?#]+))/?(?:[?#].*)?$", url)
    if m:
        url = m.group(1) + "/videos"
    return url


def _playlist_of(url: str) -> str | None:
    """Se o link é de um vídeo dentro de uma playlist, retorna o link da playlist."""
    if not is_youtube(url):
        return None
    q = parse_qs(urlparse(url).query)
    lst = (q.get("list") or [None])[0]
    if lst and q.get("v") and not lst.startswith(("RD", "UL")):  # mixes automáticos não são playlists reais
        return f"https://www.youtube.com/playlist?list={lst}"
    return None


def _thumb(info: dict) -> str | None:
    vid = info.get("id")
    thumbs = info.get("thumbnails") or []
    for t in reversed(thumbs):
        u = t.get("url") or ""
        if "mqdefault" in u or "hqdefault" in u:
            return u
    youtube = str(info.get("ie_key") or info.get("extractor_key") or "").startswith("Youtube")
    if youtube and vid and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(vid)):
        return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"
    if info.get("thumbnail"):
        return info["thumbnail"]
    return thumbs[-1]["url"] if thumbs else None


def _size(f: dict, duration) -> int | None:
    size = f.get("filesize") or f.get("filesize_approx")
    if not size and f.get("tbr") and duration:
        size = int(f["tbr"] * 1000 / 8 * duration)
    return int(size) if size else None


def _resolution(f: dict) -> int | None:
    """Resolução pelo lado menor (um vídeo vertical 1080×1920 conta como 1080p), como o yt-dlp faz."""
    if f.get("vcodec") == "none":
        return None
    w, h = f.get("width"), f.get("height")
    if w and h:
        return min(w, h)
    return h or None


def _site(info: dict) -> dict:
    key = str(info.get("extractor_key") or info.get("ie_key") or "")
    return {
        "site": info.get("webpage_url_domain") or key or None,
        "site_key": key,
        "is_youtube": key.startswith("Youtube"),
    }


def _video_summary(info: dict) -> dict:
    duration = info.get("duration")
    formats = info.get("formats") or []
    audio = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    best_audio = max(audio, key=lambda f: f.get("abr") or f.get("tbr") or 0, default=None)
    audio_size = _size(best_audio, duration) if best_audio else None

    sizes: dict[str, int] = {}
    resolutions: set[int] = set()
    for f in formats:
        res = _resolution(f)
        if not res:
            continue
        resolutions.add(res)
        s = _size(f, duration)
        if s is None:
            continue
        key = str(res)
        # Para cada resolução, estima pelo formato H.264 (padrão MP4) ou o primeiro encontrado.
        has_audio = f.get("acodec") not in (None, "none")
        is_h264 = str(f.get("vcodec") or "").startswith(("avc", "h264"))
        if key not in sizes or is_h264:
            sizes[key] = s + (0 if has_audio else (audio_size or 0))
    std = [2160, 1440, 1080, 720, 480, 360, 240, 144]
    # Mapeia resoluções incomuns (ex.: 1012 em vídeos de cinema) para o degrau mais próximo
    available = sorted({next((s for s in std if r >= s * 0.9), 144) for r in resolutions}, reverse=True)
    size_by_step = {}
    for step in available:
        cands = [int(k) for k in sizes if int(k) <= step * 1.1]
        if cands:
            size_by_step[str(step)] = sizes[str(max(cands))]

    return {
        "kind": "video",
        "id": info.get("id"),
        "url": info.get("webpage_url") or info.get("original_url"),
        "title": info.get("title") or "Sem título",
        "channel": info.get("channel") or info.get("uploader"),
        "channel_url": info.get("channel_url") or info.get("uploader_url"),
        "thumbnail": _thumb(info),
        "duration": duration,
        "view_count": info.get("view_count"),
        "like_count": info.get("like_count"),
        "upload_date": info.get("upload_date"),
        "is_live": bool(info.get("is_live")),
        "was_live": info.get("live_status") == "was_live",
        "heights": [str(h) for h in available],
        "sizes": size_by_step,
        "audio_size": audio_size,
        "has_chapters": bool(info.get("chapters")),
        "subtitle_langs": sorted(k for k in (info.get("subtitles") or {}) if k != "live_chat")[:40],
        "auto_subtitles": bool(info.get("automatic_captions")),
        **_site(info),
    }


def _playlist_summary(info: dict) -> dict:
    entries = []
    for i, e in enumerate(info.get("entries") or [], 1):
        if not e:
            continue
        vid = e.get("id")
        if e.get("_type") == "url":  # entrada "plana": url aponta para a página do vídeo
            url = e.get("url") or e.get("webpage_url")
        else:  # entrada completa: url seria o arquivo de mídia; usa a página
            url = e.get("webpage_url") or e.get("original_url") or e.get("url")
        if url and not url.startswith("http") and vid and str(e.get("ie_key") or "").startswith("Youtube"):
            url = f"https://www.youtube.com/watch?v={vid}"
        if not url or not url.startswith("http"):
            continue
        title = e.get("title") or ""
        unavailable = title in ("[Private video]", "[Deleted video]")
        entries.append({
            "index": e.get("playlist_index") or i,
            "id": vid,
            "url": url,
            "title": title or vid,
            "channel": e.get("channel") or e.get("uploader"),
            "duration": e.get("duration"),
            "thumbnail": _thumb(e),
            "unavailable": unavailable,
        })
    return {
        "kind": "playlist",
        "id": info.get("id"),
        "url": info.get("webpage_url") or info.get("original_url"),
        "title": info.get("title") or "Playlist",
        "channel": info.get("channel") or info.get("uploader"),
        "thumbnail": next((x["thumbnail"] for x in entries if x["thumbnail"] and not x["unavailable"]), None),
        "count": len(entries),
        "entries": entries,
        **_site(info),
    }


def analyze(url: str) -> dict:
    url = normalize_url(url)
    opts = engine.base_opts()
    opts.update({"extract_flat": "in_playlist", "skip_download": True, "noplaylist": True,
                 "lazy_playlist": False})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:  # noqa: BLE001
        raise ValueError(friendly_error(e)) from None
    if info is None:
        raise ValueError("Não foi possível ler esse link.")

    if info.get("_type") in ("playlist", "multi_video") or "entries" in info:
        data = _playlist_summary(info)
        if not data["entries"]:
            raise ValueError("Essa playlist está vazia ou é privada.")
        return data

    data = _video_summary(info)
    data["playlist_url"] = _playlist_of(url)
    return data
