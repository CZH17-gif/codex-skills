#!/usr/bin/env python3
"""Visible GTK test windows. Compare only synthetic samples, never log contents."""
import sys
import time

SAMPLES = ("现在UU远程真的能用吗？中文测试A7，重复重复。", "中文测试123")


def classify(text, expected):
    if not text:
        return "未输入"
    if text == expected:
        return "完全一致"
    if text == expected * 2:
        return "整段重复"
    return "有差异"


def main():
    if sys.argv[1:] == ["--self-test"]:
        for sample in SAMPLES:
            assert [classify(value, sample) for value in
                    ("", sample, sample * 2, sample[:-1] + "?")] == [
                        "未输入", "完全一致", "整段重复", "有差异"]
        assert tuple(map(len, SAMPLES)) == (24, 7)
        return
    if len(sys.argv) != 1:
        raise SystemExit("usage: python3 check-input.py [--self-test]")
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    display = Gdk.Display.get_default()
    if not display or display.get_n_monitors() != 2:
        raise SystemExit("需要在有两块活动显示器的图形桌面中运行")
    monitors = [display.get_monitor(i) for i in range(2)]
    monitors.sort(key=lambda monitor: not monitor.is_primary())
    windows = []

    def add_field(box, number, key, prompt, expected):
        box.add(Gtk.Label(label=f"{key} · {prompt}    {expected}", xalign=0))
        view = Gtk.TextView()
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        box.pack_start(view, True, True, 0)
        status = Gtk.Label(label="未输入", xalign=0)
        box.add(status)
        pending = [0]

        def compare(buf):
            pending[0] = 0
            text = buf.get_text(*buf.get_bounds(), True)
            result = f"{classify(text, expected)}    {len(text)} / {len(expected)}"
            status.set_text(result)
            print(number, key, result, flush=True)
            return False

        def changed(buf):
            if pending[0]:
                GLib.source_remove(pending[0])
            pending[0] = GLib.timeout_add(1000, compare, buf)

        hits = [0]

        def clicked(_view, _event):
            hits[0] += 1
            status.set_text(f"已点中 {number}{key} · {hits[0]} 次")
            print(number, key, "点中", hits[0], flush=True)
            return False

        view.connect("button-press-event", clicked)
        view.get_buffer().connect("changed", changed)
        return view

    def make_window(number, rect, color):
        win = Gtk.Window(title=f"UU 输入核验 · {number}")
        win.set_default_size(min(780, rect.width - 60), min(510, rect.height - 90))
        win.move(rect.x + max(10, (rect.width - 780) // 2), rect.y + 55)
        win.set_border_width(20)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        win.add(box)
        title = Gtk.Label(xalign=0)
        def refresh():
            if win not in windows:
                return False
            title.set_markup(f'<span foreground="{color}" size="xx-large"><b>测试屏 {number}　{time.strftime("%H:%M:%S")}</b></span>')
            return True

        box.add(title)
        box.add(Gtk.Label(label="只用以下样例。不要输入隐私内容或按回车。20 分钟后自动关闭。", xalign=0))
        a = add_field(box, number, "A", "手机输入法剪贴板点一次", SAMPLES[0])
        b = add_field(box, number, "B", "手动输入", SAMPLES[1])
        reset = Gtk.Button(label="清空本屏两个测试框")

        def clear(_):
            for view in (a, b):
                view.get_buffer().set_text("")
            a.grab_focus()
            print(number, "清空", flush=True)

        reset.connect("clicked", clear)
        box.add(reset)
        windows.append(win)
        refresh()
        GLib.timeout_add_seconds(1, refresh)
        win.connect("destroy", closed)
        win.show_all()

    def closed(win):
        windows.remove(win)
        if not windows:
            Gtk.main_quit()

    for index, monitor in enumerate(monitors):
        make_window(index + 1, monitor.get_geometry(), ("#008477", "#8b59d4")[index])
    GLib.timeout_add_seconds(1200, Gtk.main_quit)
    Gtk.main()


if __name__ == "__main__":
    main()
