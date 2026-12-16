"""验证本地原版页面渲染、动画回放和窗口控制，不打开真实输入源。"""

import logging
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent

from .window import Window


class Driver:
    def __init__(self, app, window):
        self.app, self.window = app, window

    def run(self, js):
        results = []
        self.window.page().runJavaScript(js, results.append)
        self.until(lambda: bool(results), 5)
        return results[0]

    def until(self, check, limit=8):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            self.app.processEvents()
            if check():
                return
            time.sleep(0.02)
        raise TimeoutError("界面自检超时")

    def wait(self, expr):
        self.until(lambda: self.run("(()=>{try{return !!(" + expr + ")}catch{return false}})()"))

    def snap(self, path):
        until = time.monotonic() + 0.25
        self.until(lambda: time.monotonic() >= until)
        if not self.window.grab().save(str(path)):
            raise OSError("截图失败")

    def close(self):
        self.window.close()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def check(app, out: Path) -> int:
    out.mkdir(parents=True, exist_ok=False)
    app.setQuitOnLastWindowClosed(False)
    win = Window(out)
    win.show()
    d = Driver(app, win)
    try:
        d.wait("document.body.dataset.page==='desk' && typeof updateTools==='function'")
        d.snap(out / "home.png")
        d.run("$('motion').click()")
        d.wait("pv.videoWidth>0 && !pv.paused")
        d.run("$('start').click()")
        d.wait("player.currentTime>0.4 && player.videoWidth>0")
        d.snap(out / "play.png")
        d.run("$('big').click()")
        d.wait("fullscreen")
        if not win.isFullScreen():
            return 2
        d.run("back()")
        d.wait("!fullscreen")
        d.run("small()")
        d.wait("document.body.classList.contains('floating')")
        d.run("small()")
        d.wait("!document.body.classList.contains('floating')")
        d.run("stop();leave();manageServers();void 0")
        d.wait("!$('login').hidden")
        d.run("$('addServer').click()")
        d.wait("$('editor').open")
        d.snap(out / "editor.png")
        d.run("back();back()")
        d.wait("!$('desk').hidden && !$('editor').open")
        return 0
    except Exception:
        logging.getLogger(__name__).exception("打包界面验证失败")
        return 1
    finally:
        d.close()
