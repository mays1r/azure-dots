"""A GTK front end for the same unprivileged installer used by ./install."""

import codecs
import os
import subprocess
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

ROOT = Path(__file__).resolve().parent.parent
LOGIN = Path.home() / ".local/share/lumenos/sddm-start"

STYLE = """
#main, #main label, #main button {font-family: Inter, sans-serif; font-size: 14px;}
#main { background: #101522; color: #eff6ff; }
#main #banner {
    background-image: linear-gradient(to right, rgba(10,20,41,.95), rgba(10,20,41,.04) 79%),
                      url("@IMAGE@");
    background-size: cover;
    background-position: center 35%;
    border-bottom: 1px solid rgba(218,234,255,.18);
    padding: 28px;
}
#main #title {font-size: 40px; font-weight: 700; letter-spacing: -1.4px; color: white;}
#main #eyebrow {font-size: 11px; font-weight: 700; color: #afdeff; letter-spacing: 2px;}
#main #section {font-size: 20px; font-weight: 600;}
#main #detail {color: #bbc9df;}
#main #path {color: #bddfff; font-family: monospace; font-size: 13px;}
#main #status {color: #c8e8ff; font-weight: 500;}
#main #error {color: #ffb0ba;}
#main #line {background: #283349; min-height: 1px;}
#main button {
    background: #1a2436; border-radius: 11px; border: 1px solid #304057;
    padding: 6px 15px; min-height: 28px; font-weight: 600;
    color: #e1eaff; box-shadow: none; text-shadow: none;
}
#main button:hover { background: #293c54; }
#main button:disabled {opacity: .52;}
#main button:focus {outline: 1px dashed #7d99c6; outline-offset: -4px;}
#main #primary {background: #a8dcff; color: #0e243b; border-color: #a8dcff;}
#main #primary:hover {background: #d3edff;}
#main #link {border: none; background: transparent; color: #a8dcff; padding: 0;}
#main #link:hover {color: white;}
#main textview text {background: #0a101c; color: #cedbf0; font: 12px monospace;}
#main progressbar trough {background: #223248; border: none;}
#main progressbar progress {background: #a8dcff; border: none;}
"""


def text(body, name, wrap=False):
    widget = Gtk.Label(label=body, xalign=0)
    widget.set_name(name)
    widget.set_line_wrap(wrap)
    if wrap:
        widget.set_max_width_chars(64)
    return widget


def column(gap=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)


class Wizard(Gtk.Window):
    def __init__(self):
        super().__init__(title="LumenOS · Установка")
        self.set_default_size(680, -1)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_name("main")
        self.proc = None
        self.buttons = []
        css = Gtk.CssProvider()
        image = (ROOT / "assets/lumen.png").as_uri()
        css.load_from_data(STYLE.replace("@IMAGE@", image).encode())
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        page = column()
        self.add(page)
        banner = column(3)
        banner.set_name("banner")
        banner.set_size_request(-1, 110)
        banner.set_valign(Gtk.Align.CENTER)
        banner.add(text("CACHYOS   /   NIRI", "eyebrow"))
        banner.add(text("LumenOS", "title"))
        page.add(banner)
        body = column(12)
        body.set_border_width(26)
        page.add(body)
        body.add(text("Отдельный рабочий стол", "section"))
        body.add(
            text(
                "LumenOS появится в меню входа. Твой текущий рабочий стол и настройки niri сохранятся.",
                "detail",
                True,
            )
        )
        home = Path.home()
        shown_path = (
            Path("~") / ROOT.relative_to(home) if ROOT.is_relative_to(home) else ROOT
        )
        path = text(str(shown_path), "path")
        path.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        path.set_selectable(True)
        path.set_can_focus(False)
        path.set_tooltip_text(str(ROOT))
        body.add(path)
        body.add(
            text("Оставь эту папку на месте. Из неё запускается сеанс.", "detail", True)
        )
        line = Gtk.Separator()
        line.set_name("line")
        line.set_margin_top(6)
        line.set_margin_bottom(6)
        body.add(line)

        self.status = text(
            "Можно заранее проверить пакеты без установки.", "status", True
        )
        self.status.set_hexpand(True)
        row = Gtk.Box(spacing=14)
        row.add(self.status)
        self.detail = Gtk.ToggleButton(label="Журнал")
        self.detail.set_name("link")
        self.detail.connect("toggled", self.toggle)
        row.add(self.detail)
        body.add(row)
        self.pulse = Gtk.ProgressBar()
        self.pulse.set_no_show_all(True)
        body.add(self.pulse)
        self.log = Gtk.TextView(
            editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.CHAR
        )
        self.log.set_pixels_above_lines(2)
        self.log.set_border_width(8)
        self.panel = Gtk.ScrolledWindow()
        self.panel.set_min_content_height(106)
        self.panel.add(self.log)
        self.panel.set_no_show_all(True)
        self.log.show()
        body.add(self.panel)

        self.row = Gtk.Box(spacing=10)
        body.add(self.row)
        self.button(
            "Проверить", "--check", "Проверить зависимости без системных изменений"
        )
        self.button(
            "Службы", "--services", "Настроить сеть, Bluetooth и звук после установки"
        )
        self.back = self.button(
            "Вернуть", "--revert", "Вернуть предыдущую копию LumenOS"
        )
        self.row.pack_start(Gtk.Box(), True, True, 0)
        primary = self.button(
            "Установить", "", "Проверить пакеты и выбрать этот сеанс LumenOS"
        )
        primary.set_name("primary")
        self.connect("delete-event", self.closing)
        self.connect("destroy", lambda *_: Gtk.main_quit())
        self.refresh()

    def button(self, label, mode, hint):
        button = Gtk.Button(label=label)
        button.set_tooltip_text(hint)
        button.connect("clicked", self.run, mode)
        self.row.add(button)
        self.buttons.append(button)
        return button

    def refresh(self):
        for button in self.buttons:
            button.set_sensitive(not self.proc)
        active = LOGIN.is_symlink() and LOGIN.resolve() == ROOT / "start"
        self.back.set_sensitive(not self.proc and active)

    def toggle(self, button):
        self.panel.set_visible(button.get_active())
        if not button.get_active():
            self.resize(self.get_allocated_width(), 1)

    def closing(self, *_):
        if self.proc:
            self.status.set_text("Дождись завершения операции.")
            return True
        return False

    def run(self, _button, mode):
        if self.proc:
            return
        self.mode = mode
        self.detail.set_active(False)
        self.log.get_buffer().set_text("")
        self.status.set_name("status")
        self.status.set_text("Выполняю операцию. Подтверди запросы в отдельных окнах.")
        args = [str(ROOT / "install")] + ([mode] if mode else [])
        try:
            self.proc = subprocess.Popen(
                args,
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=os.environ | {"LUMEN_WIZARD": "1"},
            )
        except OSError as exc:
            self.status.set_text(str(exc))
            return
        os.set_blocking(self.proc.stdout.fileno(), False)
        self.decoder = codecs.getincrementaldecoder("utf8")(errors="replace")
        self.pulse.show()
        self.refresh()
        GLib.timeout_add(110, self.tick)

    def tick(self):
        self.pulse.pulse()
        result = self.proc.poll()
        chunk = self.proc.stdout.read()
        buffer = self.log.get_buffer()
        data = self.decoder.decode(chunk or b"", final=result is not None)
        if data:
            buffer.insert(buffer.get_end_iter(), data)
            if buffer.get_char_count() > 120000:
                buffer.delete(buffer.get_start_iter(), buffer.get_iter_at_offset(20000))
            self.log.scroll_to_iter(buffer.get_end_iter(), 0, False, 0, 1)
        if result is None:
            return True
        self.proc.stdout.close()
        self.proc = None
        self.refresh()
        self.pulse.hide()
        report = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
        if result:
            self.status.set_name("error")
            self.status.set_text("Операция прервана. Подробности в журнале.")
            self.detail.set_active(True)
        elif self.mode == "--check":
            self.status.set_text("Проверка завершена. Изменений нет.")
            self.detail.set_active(True)
        elif self.mode in ("--revert", "--services"):
            self.status.set_text(
                report.strip().splitlines()[-1] if report.strip() else "Службы готовы."
            )
            self.detail.set_active(True)
        else:
            self.status.set_text("Выйди из сеанса и выбери LumenOS в меню входа.")
            if "служб" in report.lower():
                self.detail.set_active(True)
        return False


if __name__ == "__main__":
    if not Gtk.init_check()[0]:
        raise SystemExit(1)
    window = Wizard()
    window.show_all()
    Gtk.main()
