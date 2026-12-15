"""Envio de eventos do Python para a interface (window.__onEvent)."""
import json
import logging
import threading
import time

log = logging.getLogger(__name__)

_window = None
_lock = threading.Lock()
_last: dict[str, float] = {}
THROTTLE = 0.2  # segundos entre atualizações de progresso do mesmo item


def bind(window):
    global _window
    _window = window


def emit(name: str, payload, key: str | None = None, throttle: bool = False):
    if _window is None:
        return
    if throttle and key:
        now = time.monotonic()
        with _lock:
            if now - _last.get(key, 0) < THROTTLE:
                return
            _last[key] = now
    try:
        js = f"window.__onEvent && window.__onEvent({json.dumps(name)}, {json.dumps(payload, default=str)})"
        _window.evaluate_js(js)
    except Exception:  # janela fechando, etc.
        log.debug("emit falhou", exc_info=True)
