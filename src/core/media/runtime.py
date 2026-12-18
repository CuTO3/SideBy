"""音视频配置和线程启动。"""

import logging
import threading
import tomllib
from collections.abc import Callable

from src.utils.paths import config_for

log = logging.getLogger(__name__)
path = config_for(__file__)
try:
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
except (OSError, ValueError):
    log.warning("音视频配置读取失败，使用默认值", exc_info=True)
    settings = {}


def option[T: (int, float)](key: str, default: T, low: T, high: T) -> T:
    value = settings.get(key, default)
    if type(value) is not type(default) or not low <= value <= high:
        log.warning("无效配置 %s，使用默认值 %s", key, default)
        return default
    return value


ENCODER_THREADS = option("encoder_threads", 6, 1, 32)
MAX_FPS = option("max_fps", 120, 15, 120)
PREVIEW_HEIGHT = option("preview_height", 1080, 360, 1440)
PREVIEW_FPS = option("preview_fps", 30, 5, 60)
CAPTURE_TIMEOUT = option("capture_timeout", 8, 2, 60)
CLUSTER_MS = option("cluster_ms", 45, 10, 200)
AUDIO_BUFFER_MS = option("audio_buffer_ms", 160, 80, 500)
VIDEO_BUFFER_CHUNKS = option("video_buffer_chunks", 24, 6, 64)
SPEECH_THRESHOLD = option("speech_threshold", 0.02, 0.0, 1.0)
SYSTEM_RATE = option("system_kbps", 96, 32, 256) * 1000
VOICE_RATE = option("voice_kbps", 24, 8, 64) * 1000
SAMPLE_RATE = 48000
BLOCK = SAMPLE_RATE * 40 // 1000
SLICE = SAMPLE_RATE // 100


def spawn(fn: Callable, *args) -> threading.Thread:
    """在独立工作线程执行设备 IO 或编解码。"""
    t = threading.Thread(target=fn, args=args, daemon=True, name=fn.__qualname__)
    t.start()
    return t
