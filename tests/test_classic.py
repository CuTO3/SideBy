"""原版界面的回环集成。只使用临时配置和合成窗口。"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from PySide6.QtWidgets import QApplication

from src.frontend.classic.smoke import Driver
from src.frontend.classic.window import Window


def test_pair_classic(monkeypatch):
    """验证原版界面通过 Python 连接、创建、观看、弹幕和返回。"""
    monkeypatch.delenv("SIDEBY_TOKEN", raising=False)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as base:
        folder = Path(base)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        prog = (
            [os.environ["SIDEBY_TEST_RELAY"]]
            if "SIDEBY_TEST_RELAY" in os.environ
            else [sys.executable, "relay.py"]
        )
        server = subprocess.Popen(
            [*prog, "--data", base, "--host", "127.0.0.1", "--port", str(port)],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        clients = []
        try:
            for _ in range(160):
                if (folder / "token.txt").exists():
                    break
                time.sleep(0.05)
            token = (folder / "token.txt").read_text(encoding="ascii")
            for i in range(2):
                win = Window(folder / str(i))
                d = Driver(app, win)
                clients.append(d)
                win.show()
                win.bridge.profiles.save(
                    "", {"host": "127.0.0.1", "port": port, "token": token, "title": "本机联调"}
                )
                d.wait("document.body.dataset.page==='desk' && typeof updateTools==='function'")
                d.run("$('servers').click()")
                d.wait("$('profiles').querySelectorAll('button').length===3")
                d.run("$('profiles').querySelector('button:last-child').click()")
                d.wait("!$('lobby').hidden && remoteID")
                if not i:
                    d.run("$('nick').value='小林'; $('create').click()")
                else:
                    d.wait("$('rooms').querySelector('button')")
                    d.run("$('nick').value='小夏'; $('rooms').querySelector('button').click()")
                d.wait("document.body.classList.contains('inRoom')")
            a, b = clients
            a.wait("$('memberCount').textContent==='2'")
            b.run("document.querySelector('[data-user=小林]').click()")
            b.wait("isViewer() && waiting && !watching")
            assert b.run("!document.querySelector('.settings').offsetWidth && !player.controls")
            a.run("$('motion').click()")
            a.wait("pv.videoWidth>0")
            a.run("$('start').click()")
            b.wait("document.querySelector('.person.broadcast')")
            b.wait("watching && !waiting")
            b.wait("player.currentTime>0.3")
            b.run("const v=document.querySelector('.level input');v.value=35;v.oninput()")
            assert b.run("volumes.get('小林')") == 35
            b.run("$('say').value='一起看';$('chat').requestSubmit()")
            a.wait("$('dan').textContent.includes('一起看')")
            b.run("$('fold').click()")
            b.wait("document.body.classList.contains('compact')")
            assert b.run("!document.querySelector('.mediaLevel').offsetWidth")
            b.run("$('fold').click()")
            b.run("const m=document.querySelector('.mediaLevel input');m.value=40;m.oninput()")
            assert b.run("player.volume===0.4")
            assert b.run("!$('mute') && !player.muted")
            b.run("m.value=0;m.oninput()")
            assert b.run("player.volume===0 && volumes.get('小林')===35")
            b.run("m.ondblclick()")
            assert b.run("player.volume===1")
            b.run("$('motion').click()")
            b.wait("feed && isViewer()")
            b.run("$('watchShare').click()")
            a.wait("document.querySelectorAll('.person.broadcast').length===2")
            a.run("document.querySelector('[data-user=小夏]').click()")
            a.wait("player.currentTime>0.2 && stream && watching")
            b.wait("stream && watching && player.currentTime>0.4")
            b.wait("$('outFPS').textContent.includes('fps')")
            if os.getenv("SIDEBY_CLASSIC_SCREENSHOT"):
                b.snap(Path(os.environ["SIDEBY_CLASSIC_SCREENSHOT"]))
            b.run("$('watchShare').click()")
            b.wait("!stream && watching")
            b.run("document.querySelector('[data-user=小夏]').click()")
            b.wait("!watching && !$('local').hidden")
            b.run("$('exit').click()")
            b.wait("!$('lobby').hidden")
            b.run("$('logout').click()")
            b.wait("!$('login').hidden")
        finally:
            for d in clients:
                d.close()
            server.terminate()
            server.wait(timeout=5)


@pytest.mark.skipif(not os.getenv("SIDEBY_WINDOW_TEST"), reason="仅在可显示临时测试图形时运行")
def test_capture_classic():
    """启动独立的动态图形窗口，按其 HWND 采集，不读取其他窗口的缩略图。"""
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    script = """
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QLabel
app=QApplication([])
w=QLabel('Sideby')
w.setWindowTitle('Sideby Capture Fixture')
w.resize(640,360)
w.show()
print(int(w.winId()),flush=True)
clock=QTimer()
clock.timeout.connect(lambda:w.setText(w.text()[-18:]+'+'))
clock.start(25)
app.exec()
"""
    child = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    audio_child = subprocess.Popen(
        [sys.executable, "-c", script], stdout=subprocess.PIPE, text=True
    )
    try:
        audio_handle = int(audio_child.stdout.readline())
        handle = int(child.stdout.readline())
        with TemporaryDirectory() as folder:
            win = Window(Path(folder))
            d = Driver(app, win)
            try:
                win.show()
                d.wait("typeof updateTools==='function'")
                d.run(
                    "$('tone').dispatchEvent(new MouseEvent('mousedown',{bubbles:true,cancelable:true}))"
                )
                d.wait("!document.querySelector('.choices').hidden")
                if os.getenv("SIDEBY_MENU_SCREENSHOT"):
                    d.snap(Path(os.environ["SIDEBY_MENU_SCREENSHOT"]))
                d.run("document.querySelectorAll('.choices button')[1].click()")
                assert d.run(
                    "$('tone').value==='#80ffdd' && document.querySelector('.choices').hidden"
                )
                key = f"window:{handle}"
                assert any(row[0] == key for row in win.bridge.sources.list("window", False))
                d.run(f"capture(['{key}','本机测试源']);void 0")
                d.wait("pv.videoWidth>0 && feed")
                assert not win.bridge.share.encoding
                d.run("$('start').click()")
                d.wait("player.currentTime>0.35")
                d.run("document.querySelector('[data-p]').click()")
                d.until(lambda: win.bridge.share.mode == (540, 120))
                d.wait("player.videoHeight<=540 && player.currentTime>1.2 && stream")
                d.run("$('overlay').click()")
                d.wait("above")
                d.run("drawLine('置顶检查')")
                d.until(lambda: win.overlay.isVisible() and bool(win.overlay.notes))
                d.run("$('overlay').click()")
                d.wait("!above")
                d.run("$('pause').click()")
                d.until(lambda: not win.bridge.share.encoding)
                d.run("$('pause').click()")
                d.wait("player.currentTime>0.6 && !player.paused")
                d.run("$('start').click()")
                d.until(lambda: not win.bridge.share.encoding)
                d.run(
                    "kind='window';items=[['"
                    + key
                    + "','测试应用','']];$('picker').showModal();render()"
                )
                d.run("document.querySelectorAll('.checks input')[1].click()")
                if os.getenv("SIDEBY_PICKER_SCREENSHOT"):
                    d.snap(Path(os.environ["SIDEBY_PICKER_SCREENSHOT"]))
                assert d.run("!selection.size && audioKeys.size===1 && !$('applySources').disabled")
                d.run("$('applySources').click()")
                d.wait("audioOnly() && !$('audioPreview').hidden")
                d.run("$('start').click()")
                d.wait("trackKind===2 && player.currentTime>0.35 && !player.videoWidth")
                assert win.bridge.share.preview is None
                audio_key = f"window:{audio_handle}"
                assert any(row[0] == audio_key for row in win.bridge.sources.list("window", False))
                d.run(
                    f"items=[['{key}','画面应用',''],['{audio_key}','声音应用','']];"
                    "selection.clear();audioKeys.clear();$('picker').showModal();render();"
                    "document.querySelectorAll('.checks input')[0].click();"
                    "document.querySelectorAll('.checks input')[3].click()"
                )
                if os.getenv("SIDEBY_PICKER_SCREENSHOT"):
                    d.snap(Path(os.environ["SIDEBY_PICKER_SCREENSHOT"]))
                d.run("$('applySources').click()")
                d.wait("trackKind===1 && player.currentTime>0.4 && player.videoWidth>0")
                assert win.bridge.share._selection == ([{"window_hwnd": handle}], [audio_handle])
                assert win.bridge.share.preview is not None
                d.run("$('start').click()")
                d.until(lambda: not win.bridge.share.encoding)
                d.run("$('endPreview').click()")
                d.until(lambda: win.bridge.share is None)
            finally:
                d.close()
    finally:
        child.terminate()
        audio_child.terminate()
        child.wait(timeout=6)
        audio_child.wait(timeout=6)
