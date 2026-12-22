#!/usr/bin/python3
"""由用户在 X11 桌面上选定一个报销窗口，保存变化的步骤图。"""

import os
import shutil
import time
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk, Wnck
from PIL import Image, ImageDraw

ROOT = Path.home() / ".local/share/expense-reimbursement/sessions"


def save_step(folder, picture, point, number, previous):
    # Compare full RGB pixels before adding the cursor. A single cent can change one glyph.
    current = picture.size, picture.tobytes()
    if previous == current:
        return previous
    if point:
        x, y = point
        ImageDraw.Draw(picture).ellipse(
            (x - 10, y - 10, x + 10, y + 10), outline="#fa4e23", width=2
        )
    path = folder / f"{number:04d}.png"
    temp = path.with_suffix(".part")
    picture.save(temp, "PNG", compress_level=2)
    temp.replace(path)
    return current


class Recorder:
    def __init__(self):
        self.screen = Wnck.Screen.get_default()
        self.win = Gtk.Window(title="费用报销 · 本地步骤记录")
        self.win.connect("destroy", Gtk.main_quit)
        self.win.set_border_width(16)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.win.add(box)
        info = Gtk.Label(
            label="登录后选一个独立窗口，录制期间请勿在该窗口切换其他标签页。\n只在该窗口处于前台时保存步骤图。画面可能包含金额和个人信息。\n页面稳定后停 1 秒。切走即暂停，最长 15 分钟。无音频，不记录按键。"
        )
        box.add(info)
        self.choice = Gtk.ComboBoxText()
        box.add(self.choice)
        self.status = Gtk.Label(label="尚未开始")
        self.status.set_selectable(True)
        box.add(self.status)
        buttons = Gtk.Box(spacing=8)
        box.add(buttons)
        for label, fn in [
            ("刷新窗口", self.refresh),
            ("开始记录", self.start),
            ("结束并保存", self.stop),
            ("查看末张", self.review),
        ]:
            b = Gtk.Button(label=label)
            b.connect("clicked", fn)
            buttons.add(b)
        self.refresh_button, self.start_button, self.stop_button, self.review_button = (
            buttons.get_children()
        )
        self.review_button.set_sensitive(False)
        self.stop_button.set_sensitive(False)
        self.running = False
        self.refresh()
        self.win.show_all()

    def refresh(self, *args):
        self.screen.force_update()
        self.choice.remove_all()
        for w in self.screen.get_windows():
            if (
                w.get_window_type() == Wnck.WindowType.NORMAL
                and w.get_pid() != os.getpid()
            ):
                self.choice.append(str(w.get_xid()), (w.get_name() or "窗口")[:65])
        self.choice.set_active(-1)

    def review(self, *args):
        if self.count:
            path = self.folder / f"{self.count:04d}.png"
            try:
                Gio.AppInfo.launch_default_for_uri(path.as_uri(), None)
            except GLib.Error:
                self.status.set_text(f"请打开 {path}")

    def start(self, *args):
        if not self.choice.get_active_id():
            self.status.set_text("请先选择已登录的报销窗口")
            return
        self.xid = int(self.choice.get_active_id())
        self.target = Wnck.Window.get(self.xid)
        if not self.target:
            self.status.set_text("请刷新后重新选择")
            return
        self.folder = ROOT / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        try:
            self.folder.mkdir(mode=0o700, parents=True)
        except OSError as e:
            self.status.set_text(f"未开始，无法创建记录目录 · {e.strerror}")
            return
        self.review_button.set_sensitive(False)
        self.last_frame = None
        self.slow = False
        self.count, self.previous, self.started = 0, None, time.monotonic()
        self.running = True
        self.toggle()
        self.timer = GLib.timeout_add(250, self.tick)
        self.status.set_text("请切回选定窗口开始演示")

    def toggle(self):
        for w in (self.choice, self.start_button, self.refresh_button):
            w.set_sensitive(not self.running)
        self.stop_button.set_sensitive(self.running)

    def stop(self, *args, reason="已停止"):
        if self.running:
            self.running = False
            GLib.source_remove(self.timer)
            self.toggle()
            self.previous = None
            notice = (
                "没有录到画面，请重新选择窗口。"
                if not self.count
                else f"共保存 {self.count} 张。"
            )
            if self.slow:
                notice += "曾有采样间隔超过 1 秒，请核对关键步骤。"
            self.status.set_text(f"{reason}，{notice}\n{self.folder}")

    def tick(self):
        if time.monotonic() - self.started > 900:
            self.stop(reason="已到记录上限")
            return False
        if Wnck.Window.get(self.xid) != self.target:
            self.stop(reason="原窗口已关闭")
            return False
        if self.screen.get_active_window() != self.target or self.target.is_minimized():
            self.last_frame = None
            self.status.set_text(f"已暂停 · 已保存 {self.count} 张，切回所选窗口继续")
            return True
        try:
            d = Gdk.Display.get_default()
            win = GdkX11.X11Window.foreign_new_for_display(d, self.xid)
            if not win:
                raise RuntimeError()
            w, h = win.get_width(), win.get_height()
            buf = Gdk.pixbuf_get_from_window(win, 0, 0, w, h)
            if not buf:
                raise RuntimeError()
            now = time.monotonic()
            if self.last_frame is not None and now - self.last_frame > 1:
                self.slow = True
            self.last_frame = now
            mode = "RGBA" if buf.get_has_alpha() else "RGB"
            pic = Image.frombytes(
                mode,
                (buf.get_width(), buf.get_height()),
                buf.get_pixels(),
                "raw",
                mode,
                buf.get_rowstride(),
            ).convert("RGB")
            _, x, y, _ = win.get_device_position(d.get_default_seat().get_pointer())
            point = (
                (round(x * pic.width / w), round(y * pic.height / h))
                if 0 <= x < w and 0 <= y < h
                else None
            )
            if shutil.disk_usage(self.folder).free < 512 * 1024**2:
                self.stop(reason="剩余空间低于 512 MB，已停止")
                return False
            result = save_step(self.folder, pic, point, self.count + 1, self.previous)
            if result is not self.previous:
                self.count += 1
                self.review_button.set_sensitive(True)
                self.previous = result
            self.status.set_text(f"正在记录 · {self.count} 张")
        except (OSError, ValueError, TypeError, RuntimeError, GLib.Error) as e:
            self.stop(reason=f"无法保存画面，已停止 {type(e).__name__}")
            return False
        return True


if __name__ == "__main__":
    os.umask(0o077)
    if not isinstance(Gdk.Display.get_default(), GdkX11.X11Display):
        raise SystemExit("需要 X11 桌面，请改用手动截图。")
    recorder = Recorder()
    Gtk.main()
