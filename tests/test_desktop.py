"""只用本机和合成媒体验证两个真正的窗口、连接和中转进程。"""

import os
import socket
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import numpy as np
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QSlider

from src.core import media
from src.frontend.settings import STYLE, Settings, load
from src.frontend.window import Window


def test_desktop_config():
    with TemporaryDirectory() as temp:
        config = Path(temp) / "settings.toml"
        config.write_text("port=-1", encoding="utf-8")
        assert load(config) == Settings()
        config.write_text("port=28700", encoding="utf-8")
        assert load(config).port == 28700


@pytest.mark.skipif(sys.platform != "win32", reason="Windows GUI")
def test_pair(monkeypatch):
    """可通过 SIDEBY_TEST_RELAY 指定打包后的独立程序。"""
    monkeypatch.delenv("SIDEBY_TOKEN", raising=False)
    monkeypatch.setattr(media.Mixer, "run", lambda self: None)
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLE)

    def wait(condition, seconds=6):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            app.processEvents()
            if condition():
                return
            time.sleep(0.005)
        pytest.fail("等待本机事件超时")

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        prog = (
            [os.environ["SIDEBY_TEST_RELAY"]]
            if "SIDEBY_TEST_RELAY" in os.environ
            else [sys.executable, "relay.py"]
        )
        args = ["--host", "127.0.0.1", "--port", str(port), "--data", tmp]
        proc = subprocess.Popen(prog + args, creationflags=subprocess.CREATE_NO_WINDOW)
        windows = []
        try:
            wait(lambda: (folder / "token.txt").exists() or proc.poll() is not None)
            assert proc.poll() is None
            token = (folder / "token.txt").read_text(encoding="ascii")
            for name in ["甲", "乙"]:
                win = Window()
                windows.append(win)
                win.setAttribute(Qt.WA_DontShowOnScreen)
                win.settings = QSettings(str(folder / (name + ".ini")), QSettings.IniFormat)
                win.show()
                win.host.setText("127.0.0.1")
                win.port.setText(str(port))
                win.nick.setText(name)
                win.token.setText(token)
                win.connect_server()
                wait(lambda win=win: win.stack.currentIndex() == 1)
                win.pw.setText("测试")
                if name == "乙":
                    win.code.setText(windows[0].room)
                win.enter("create" if name == "甲" else "join")
                wait(lambda win=win: win.stack.currentIndex() == 2)
            a, b = windows
            wait(lambda: len(a.members) == 2 and len(b.members) == 2)
            a.send("start")
            a.send("mic", "on")
            wait(lambda: b.members["甲"] and b.mics["甲"])
            b.watch("甲")
            wait(lambda: a.n == 1)
            b.side.findChildren(QSlider)[-1].setValue(37)
            assert b.mix.volumes["甲"] == 0.37
            a.chat.setText("你好")
            a.post()
            wait(lambda: len(b.canvas.notes) > 0)
            samples = np.sin(np.arange(1920) * 0.03).astype("float32").reshape(-1, 1)
            for packet in media.Voice().packets(samples):
                a.send(packet)
            wait(lambda: "甲" in b.mix.tracks)
            assert np.max(abs(b.mix.mix())) > 0
            mux = media.Mux(320, 180, 60, 600, True, a.send)
            for i in range(60):
                frame = av.VideoFrame.from_ndarray(
                    np.full((180, 320, 3), i, np.uint8), format="rgb24"
                )
                mux.frame(frame, i, deque([np.repeat(samples, 2, axis=1)]))
                app.processEvents()
                time.sleep(0.012)
            mux.close()
            wait(lambda: b.player and b.player.frames >= 50 and None in b.mix.tracks)
            assert b.player.image.shape == (180, 320, 3)
            b.full(True)
            assert b.isFullScreen()
            b.full(False)
            a.send("stop")
            wait(lambda: not b.target)
            b.leave()
            wait(lambda: b.stack.currentIndex() == 1)
            b.switch_server()
            assert b.stack.currentIndex() == 0
        finally:
            for win in windows:
                win.close()
            proc.terminate()
            proc.wait(timeout=5)
