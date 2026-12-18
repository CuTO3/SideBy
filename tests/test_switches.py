"""真实 Qt 鼠标点击，音频设备用延时就绪的测试桩代替。"""

import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from src.core import media
from src.frontend.classic.smoke import Driver
from src.frontend.classic.window import Window


def test_switches(monkeypatch):
    def record(stop, mic, packet, fail, meter, gain, hwnd, ready):
        time.sleep(0.12)
        ready()
        stop.wait(5)

    monkeypatch.setattr(media, "record", record)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    folder = TemporaryDirectory()
    win = Window(Path(folder.name))
    d = Driver(app, win)
    try:
        win.show()
        d.wait("typeof updateTools==='function'")

        def point(name):
            return QPoint(
                *json.loads(
                    d.run(
                        "(()=>{const r=$('"
                        + name
                        + "').nextElementSibling.getBoundingClientRect();"
                        "return JSON.stringify([Math.round(r.x+10),Math.round(r.y+10)])})()"
                    )
                )
            )

        def click(pos):
            QTest.mouseClick(win.focusProxy(), Qt.LeftButton, Qt.NoModifier, pos)

        def state(name, enabled):
            expr = "getComputedStyle($('" + name + "').nextElementSibling,'::before').marginLeft"
            d.wait(expr + "==='" + ("16px" if enabled else "0px") + "'")

        for name in ("interp", "sound", "mic"):
            pos = point(name)
            for _ in range(4):
                click(pos)
            state(name, False)
            click(pos)
            state(name, True)
        d.wait("micStream && $('micLabel').textContent==='麦克风'")
        assert win.bridge.interpolate
        if os.getenv("SIDEBY_SWITCH_SCREENSHOT"):
            d.snap(Path(os.environ["SIDEBY_SWITCH_SCREENSHOT"]))
        for name in ("interp", "sound", "mic"):
            click(point(name))
            state(name, False)
        d.until(lambda: win.bridge.mic is None and not win.bridge.interpolate)
        assert d.run("!micStream")
        click(point("mic"))
        d.until(lambda: win.bridge.mic is not None)
        win.bridge.failed(win.bridge.mic, "测试异常")
        state("mic", False)
        d.wait("$('msg').textContent.includes('测试异常')")
        assert not d.run("!!micStream")
    finally:
        d.close()
        folder.cleanup()
