"""在本机 WebEngine 播放合成 WebM，验证实际 Chromium MSE 行为。"""

import base64
import time
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from src.core.media import Mux
from src.frontend.classic.smoke import Driver
from src.frontend.classic.window import Window


def packets(audio, fps):
    out = []
    for width in (320, 384):
        mux = Mux(width, 180, fps, 800, audio, out.append)
        for i in range(fps + 20):
            arr = np.zeros((180, width, 4), np.uint8)
            arr[:, i : i + 30, 0] = 255
            mux.frame(av.VideoFrame.from_ndarray(arr, format="bgra"), i, deque())
        mux.close()
    return out


@pytest.mark.parametrize("audio", [True, False])
@pytest.mark.parametrize("fps", [60, 120])
def test_classic_mux(audio, fps):
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as folder:
        win = Window(Path(folder))
        d = Driver(app, win)
        try:
            win.show()
            d.wait("document.body.dataset.page==='desk' && typeof updateTools==='function'")
            d.run(
                "watching=true;tab(false);player.muted=true;window.faults=[];syncVideo=()=>{faults.push(player.error?.message||'sync')};player.addEventListener('error',()=>faults.push(player.error?.message));void 0"
            )
            for b in packets(audio, fps):
                win.bridge.streamEvent.emit("video", base64.b64encode(b).decode())
                app.processEvents()
                time.sleep(0.65 / fps)
            t = time.monotonic() + 1
            d.until(lambda: time.monotonic() > t)
            assert d.run("faults.length===0"), d.run("JSON.stringify(faults.slice(0,2))")
            d.wait("player.currentTime>1.5 && player.videoWidth===384")
            assert d.run("faults.length===0 && sb.buffered.length===1")
        finally:
            d.close()
