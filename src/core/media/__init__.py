"""音视频子系统公共接口，导入时不打开任何设备。"""

import av as av

from .audio import Mixer, Voice, record
from .capture import Share
from .runtime import spawn
from .video import Mux, Player

__all__ = ["Mixer", "Mux", "Player", "Share", "Voice", "av", "record", "spawn"]
