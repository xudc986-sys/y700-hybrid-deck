#!/usr/bin/python3
"""A window-scoped touchpad and toolbar for Y700's embedded X11 Firefox."""
import ctypes as C
import os
from pathlib import Path
import runpy
import signal
import socket
import subprocess as sp
import sys
import time

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gtk, Gdk, GLib, GdkX11
BASE = Path(__file__).resolve().parent
Pad = runpy.run_path(str(BASE/'y700_pad.py'))['Pad']
I, U, P, D = C.c_int, C.c_ulong, C.c_void_p, C.c_double
x = C.CDLL('libX11.so.6')
xi = C.CDLL('libXi.so.6')
xt = C.CDLL('libXtst.so.6')


def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args
    return f


class Mask(C.Structure):
    _fields_ = [('device', I), ('size', I), ('bits', P)]


class Cookie(C.Structure):
    _fields_ = [('type', I), ('serial', U), ('sent', I), ('display', P),
                ('extension', I), ('event', I), ('cookie', C.c_uint), ('data', P)]


class Touch(C.Structure):
    _fields_ = Cookie._fields_[:6] + [('time', U), ('device', I), ('source', I),
                ('id', I), ('root', U), ('win', U), ('child', U),
                ('rx', D), ('ry', D), ('x', D), ('y', D)]


class XInput:
    def __init__(self, parent, browser):
        self.parent, self.browser = parent, browser
        self.d = bind(x, 'XOpenDisplay', P, C.c_char_p)(None)
        if not self.d:
            raise RuntimeError('no X display')
        self.root = bind(x, 'XDefaultRootWindow', U, P)(self.d)
        self.op = I()
        if not bind(x, 'XQueryExtension', I, P, C.c_char_p, P, P, P)(
                self.d, b'XInputExtension', C.byref(self.op), C.byref(I()), C.byref(I())):
            raise RuntimeError('no XI2')
        major, minor = I(2), I(2)
        if bind(xi, 'XIQueryVersion', I, P, P, P)(self.d, C.byref(major), C.byref(minor)) or minor.value < 2:
            raise RuntimeError('no XI2 touch')
        bind(xi, 'XIGrabTouchBegin', I, P, I, U, I, P, I, P)
        bind(xi, 'XIUngrabTouchBegin', I, P, I, U, I, P)
        bind(xi, 'XIAllowTouchEvents', I, P, I, C.c_uint, U, I)
        bind(x, 'XPending', I, P)
        bind(x, 'XNextEvent', I, P, P)
        bind(x, 'XGetEventData', I, P, P)
        bind(x, 'XFreeEventData', None, P, P)
        bind(x, 'XFlush', I, P)
        bind(x, 'XSync', I, P, I)
        bind(x, 'XMoveWindow', I, P, U, I, I)
        bind(x, 'XRaiseWindow', I, P, U)
        bind(x, 'XReparentWindow', I, P, U, U, I, I)
        bind(x, 'XGetInputFocus', I, P, P, P)
        bind(x, 'XSetInputFocus', I, P, U, I, U)
        bind(x, 'XInternAtom', U, P, C.c_char_p, I)
        bind(x, 'XGetWindowProperty', I, P, U, U, C.c_long, C.c_long, I, U, P, P, P, P, P)
        bind(x, 'XFree', I, P)
        bind(x, 'XStringToKeysym', U, C.c_char_p)
        bind(x, 'XKeysymToKeycode', C.c_ubyte, P, U)
        bind(xt, 'XTestFakeKeyEvent', I, P, C.c_uint, I, U)
        bind(xt, 'XTestFakeMotionEvent', I, P, I, I, I, U)
        bind(xt, 'XTestFakeButtonEvent', I, P, C.c_uint, I, U)
        self.window_atom, self.app_atom = [x.XInternAtom(self.d, a, 0) for a in
                                          (b'GAMESCOPE_FOCUSED_WINDOW', b'GAMESCOPE_FOCUSED_APP')]
        self.fd = bind(x, 'XConnectionNumber', I, P)(self.d)
        self.touch_atom = x.XInternAtom(self.d, b'STEAM_TOUCH_CLICK_MODE', 0)
        self.changed_mode = False
        self.controls = {}
        bind(x, 'XChangeProperty', I, P, U, U, U, I, I, P, I)

    def prop(self, atom):
        data, n = P(), U()
        x.XGetWindowProperty(self.d, self.root, atom, 0, 1, 0, 6, C.byref(U()),
                             C.byref(I()), C.byref(n), C.byref(U()), C.byref(data))
        if data:
            try:
                if n.value:
                    return C.cast(data, C.POINTER(U))[0]
            finally:
                x.XFree(data)
        return None

    def active(self):
        return self.prop(self.window_atom) == self.parent and self.prop(self.app_atom) not in (
            None, 0, 1, 769, 4294967295)

    def passthrough(self, restore=False):
        # Steam can select left-click emulation at app launch. Only update
        # while our own window has focus. Steam owns subsequent transitions.
        old, new = (4, 1) if restore else (1, 4)
        if restore and not self.changed_mode:
            return
        if self.prop(self.touch_atom) == old and self.active():
            x.XChangeProperty(self.d, self.root, self.touch_atom, 6, 32, 0, C.byref(U(new)), 1)
            x.XFlush(self.d)
            self.changed_mode = not restore

    def capture(self, on, wid=None):
        # Passive on this child only. No global device grab or Gamescope mode changes.
        wid = wid or self.browser
        mods = (I*2)(1 << 31, 0)
        if on:
            bits = C.c_uint((1 << 18) | (1 << 19) | (1 << 20))
            mask = Mask(1, 4, C.addressof(bits))
            rc = xi.XIGrabTouchBegin(self.d, 1, wid, 0, C.byref(mask), 1, mods)
            if rc or mods[1]:
                return False
        else:
            xi.XIUngrabTouchBegin(self.d, 1, wid, 1, mods)
        x.XSync(self.d, 0)
        return True

    def drain(self, deliver):
        buf = (C.c_long*24)()
        while x.XPending(self.d):
            x.XNextEvent(self.d, buf)
            e = Cookie.from_buffer(buf)
            if e.type != 35 or e.extension != self.op.value or not x.XGetEventData(self.d, buf):
                continue
            try:
                if e.event not in (18, 19, 20):
                    continue
                t = Touch.from_address(e.data)
                callback = self.controls.get(t.win, deliver if t.win == self.browser else None)
                if not callback:
                    continue
                if e.event == 18:
                    xi.XIAllowTouchEvents(self.d, t.device, t.id, t.win, 6)
                    x.XFlush(self.d)
                callback(('down', 'move', 'up')[e.event-18], t.id, time.monotonic(), t.x, t.y)
            finally:
                x.XFreeEventData(self.d, buf)

    def key(self, *names):
        if not self.active():
            return
        codes = [x.XKeysymToKeycode(self.d, x.XStringToKeysym(k.encode())) for k in names]
        if not all(codes):
            return
        x.XSetInputFocus(self.d, self.browser, 2, 0)
        for code in codes:
            xt.XTestFakeKeyEvent(self.d, code, 1, 0)
        for code in reversed(codes):
            xt.XTestFakeKeyEvent(self.d, code, 0, 0)
        x.XFlush(self.d)


CSS = b"""
window {background:#0d1c32; color:#f0f6fe;}
* {font-family:"Noto Sans CJK SC",sans-serif; font-size:31px; font-weight:500;}
button {background:#203d53; border-radius:17px; padding:0 10px; border:none;
        box-shadow:none; color:#e7f2fc; text-shadow:none; outline:none;}
button:hover {background:#325976;}
button:active, button.pressed {background:#457895;}
button:disabled {background:#152b3b; color:#8098a6;}
button.submit {background:#75dfc8; color:#0a2830; font-weight:bold;}
button.exit {background:#4a2934; color:#ffbcc0;}
button.submit.pressed, button.exit.pressed {background:#59acac;color:white;}
label.preview {color:#f7fbff;}
button.handle {background:#1c3950; color:#b5ffec; border-radius:22px;}
"""


class PanelBase:
    def __init__(self, io, width, height, leave):
        self.io = io
        self.w, self.h = width, height
        self.leave = leave
        self.pad = Pad(self.send)
        self.enabled = self.held = False
        self.pos = [width/2, height/2]
        self.keyboard = None
        self.dismiss_grab = False
        self.fingers = set()
        self.pressed = None
        self.io.passthrough()
        self.confirm = 0
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 700)
        self.bar, row = self.popup()
        self.handle = self.button(row, '', self.menu, 204, 76, 'handle')
        self.handle.get_accessible().set_name('触控工具栏')
        self.handle.connect('draw', self.draw_handle)
        self.hotspot = None
        self.notice = None
        self.bar.connect('hide', self.hide_hotspot)
        self.menu_win, group = self.popup(18)
        group.set_orientation(Gtk.Orientation.VERTICAL)
        guide=Gtk.Label(label='指针模式    ·    单指移动    ·    轻点左击    ·    长按拖动    ·    双指滚动')
        guide.get_style_context().add_class('tip')
        group.add(guide)
        row=Gtk.Box(spacing=group.get_spacing())
        group.add(row)
        self.button(row, '返回', self.back, 156)
        self.switch = self.button(row, '指针', self.toggle, 195, style='submit')
        self.button(row, '中文键盘', self.keys, 204)
        self.button(row, '截图', self.shot, 154)
        self.button(row, '收起', self.fold, 146)
        self.exit_btn = self.button(row, '退出应用', self.exit, 214, style='exit')
        self.exit_btn.set_margin_start(50)
        self.restore, row = self.popup()
        self.button(row, '恢复触屏', self.toggle, 206, 70, 'submit')
        self.arrow, row = self.popup()
        self.arrow.set_size_request(46, 58)
        self.arrow.connect_after('draw', self.draw)
        self.show(self.bar, bottom=6)
        GLib.io_add_watch(io.fd, GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.read)
        GLib.timeout_add(90, self.tick)

    def popup(self, border=0):
        win = Gtk.Window(type=Gtk.WindowType.POPUP)
        win.set_accept_focus(False)
        win.set_resizable(False)
        row = Gtk.Box(spacing=14)
        row.set_border_width(border)
        win.add(row)
        win.realize()
        win.get_display().sync()
        x.XReparentWindow(self.io.d, win.get_window().get_xid(), self.io.parent, 0, 0)
        x.XSync(self.io.d, 0)
        return win, row

    def show(self, win, bottom=96, left=None):
        win.show_all()
        win.get_display().sync()
        w, h = win.get_preferred_size()[1].width, win.get_preferred_size()[1].height
        xid = win.get_window().get_xid()
        if xid not in self.io.controls and self.io.capture(True, xid):
            self.io.controls[xid] = lambda *args: self.control_touch(win, *args)
        x.XMoveWindow(self.io.d, xid, (self.w-w)//2 if left is None else left, self.h-h-bottom)
        x.XRaiseWindow(self.io.d, xid)
        x.XFlush(self.io.d)

    def hide_hotspot(self, *_):
        if self.hotspot:
            bind(x,'XUnmapWindow',I,P,U)(self.io.d,self.hotspot)
            x.XFlush(self.io.d)

    def map_hotspot(self, left, top, width, height):
        # X Shape clips input as well as paint. A non-drawing sibling below
        # the line keeps the original finger target for native XI2 events.
        d=self.io.d
        if self.hotspot is None:
            create=bind(x,'XCreateWindow',U,P,U,I,I,I,I,I,I,I,P,U,P)
            self.hotspot=create(d,self.io.parent,left,top,width,height,0,0,2,None,0,None)
            if not self.io.capture(True,self.hotspot):
                bind(x,'XDestroyWindow',I,P,U)(d,self.hotspot)
                self.hotspot=None
                return
            self.io.controls[self.hotspot]=lambda *args:self.control_touch(self.bar,*args)
        bind(x,'XMoveResizeWindow',I,P,U,I,I,I,I)(d,self.hotspot,left,top,width,height)
        bind(x,'XMapRaised',I,P,U)(d,self.hotspot)
        x.XRaiseWindow(d,self.bar.get_window().get_xid())
        x.XFlush(d)

    def draw_handle(self, button, cr):
        if self.notice:
            return False
        a,b,w,h=self.line_rect()
        # Crisp neutral edge keeps the pale line visible over a white page.
        edge=max(1,self.s(2))
        cr.set_source_rgb(.44,.49,.55)
        cr.paint()
        color=(.91,.93,.96)
        if self.enabled:
            color=(1,.87,.64) if self.scrolling else (.70,.98,.92)
        if button.get_style_context().has_class('pressed'):
            color=(1,1,1)
        cr.set_source_rgb(*color)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(max(1,h-2*edge))
        cr.move_to(a+h/2,b+h/2)
        cr.line_to(a+w-h/2,b+h/2)
        cr.stroke()
        return True

    def line_rect(self):
        dims=self.bar.get_preferred_size()[1]
        w,h=(self.s(166),self.s(56)) if self.notice else (self.s(156),max(5,self.s(14)))
        return (dims.width-w)//2,(dims.height-h)//2+(0 if self.notice else self.s(11)),w,h

    def control_touch(self, win, kind, slot, now, px, py):
        # Game Mode may deliver native XI2 without GTK's emulated button click.
        # Activate only the same visible button on release, never after swiping.
        def hit(widget):
            if not widget.get_mapped() or not widget.is_sensitive():
                return None
            if isinstance(widget, Gtk.Button):
                pos = widget.translate_coordinates(win, 0, 0)
                if pos and 0 <= px-pos[0] < widget.get_allocated_width() and 0 <= py-pos[1] < widget.get_allocated_height():
                    return widget
            elif isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    b = hit(child)
                    if b is not None:
                        return b
        if kind == 'down':
            if self.pressed and self.pressed[0]:
                self.pressed[0].get_style_context().remove_class('pressed')
            self.fingers.add(slot)
            self.pressed = (hit(win), px, py, now) if len(self.fingers) == 1 else None
            if self.pressed and self.pressed[0]:
                self.pressed[0].get_style_context().add_class('pressed')
        if kind == 'up':
            self.fingers.discard(slot)
        if not self.pressed:
            return
        button, x0, y0, start = self.pressed
        limit = getattr(self,'scale',1)*36
        cancel = max(abs(px-x0),abs(py-y0)) > limit or now-start > 1.5
        if button and (cancel or kind=='up'):
            button.get_style_context().remove_class('pressed')
        if cancel:
            self.pressed = None
        elif kind == 'up':
            self.pressed = None
            if button and not self.fingers and self.io.active() and hit(win) is button:
                button.clicked()

    def button(self, row, name, fn, w, h=88, style=''):
        b = Gtk.Button(label=name)
        b.set_size_request(w, h)
        b.set_can_focus(False)
        if style:
            b.get_style_context().add_class(style)
        b.connect('clicked', lambda *_: fn() if self.io.active() else None)
        row.add(b)
        return b

    def draw(self, win, cr):
        points = [(3,3),(40,34),(24,34),(33,51),(23,56),(15,39),(3,51)]
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.move_to(*points[0])
        for p in points[1:]:
            cr.line_to(*p)
        cr.close_path()
        cr.set_source_rgb(*((.96,.61,.18) if self.held else (.42,.99,.83)))
        cr.fill_preserve()
        cr.set_line_width(3)
        cr.set_source_rgb(.04,.10,.15)
        cr.stroke()

    def show_arrow(self):
        self.arrow.show_all()
        self.arrow.get_display().sync()
        # Apply X Shape after mapping: GTK resets input regions on show.
        shape = bind(C.CDLL('libXext.so.6'), 'XShapeCombineRectangles', None,
                     P, U, I, I, I, P, I, I, I)
        wid = self.arrow.get_window().get_xid()
        shape(self.io.d, wid, 2, 0, 0, None, 0, 0, 0)
        rects = [(0, i, min(45, int(i*1.18)+5), 1) for i in range(36)]
        rects += [(0, i, 34, 1) for i in range(36, 57)]
        data = (C.c_short*(4*len(rects)))(*(n for r in rects for n in r))
        shape(self.io.d, wid, 0, 0, 0, data, len(rects), 0, 0)
        self.send('move', 0, 0)

    def read(self, *_):
        self.io.drain(self.touch)
        return True

    def touch(self, kind, slot, now, px, py):
        if kind == 'down' and self.menu_win.get_visible():
            self.fold()
            self.pad.cancel()
            return
        if self.enabled:
            self.pad.touch(kind, slot, now, px, py)

    def tick(self):
        if not self.io.active():
            if self.pressed and self.pressed[0]:
                self.pressed[0].get_style_context().remove_class('pressed')
            self.pressed = None
            self.fingers.clear()
            self.fold()
            if self.enabled:
                self.disable()
        else:
            self.io.passthrough()
            self.io.drain(self.touch)
            self.pad.tick(time.monotonic())
        if self.confirm and time.monotonic() > self.confirm:
            self.confirm = 0
            self.exit_btn.set_label('退出应用')
        return True

    def send(self, action, *args):
        d = self.io.d
        if action == 'release':
            if self.held:
                # Xwayland moves its core pointer to the last touch on TouchEnd.
                if self.io.active():
                    xt.XTestFakeMotionEvent(d, -1, *map(round, self.pos), 0)
                xt.XTestFakeButtonEvent(d, 1, 0, 0)
                self.held = False
                self.arrow.queue_draw()
                x.XFlush(d)
            return
        if not self.enabled or not self.io.active():
            return
        if action == 'move':
            for i, limit in enumerate((self.w, self.h)):
                self.pos[i] = min(limit-1, max(0, self.pos[i]+args[i]))
        px, py = map(round, self.pos)
        x.XMoveWindow(d, self.arrow.get_window().get_xid(), px, py)
        xt.XTestFakeMotionEvent(d, -1, px, py, 0)
        if action == 'press':
            xt.XTestFakeButtonEvent(d, 1, 1, 0)
            self.held = True
            self.arrow.queue_draw()
        elif action in ('click','wheel'):
            b = args[0] if action == 'click' else (4 if args[0]>0 else 5)
            for _ in range(1 if action == 'click' else min(8, abs(args[0]))):
                xt.XTestFakeButtonEvent(d, b, 1, 0)
                xt.XTestFakeButtonEvent(d, b, 0, 0)
        x.XFlush(d)

    def disable(self):
        self.pad.cancel()
        self.send('release')
        if self.enabled:
            self.io.capture(False)
        self.enabled = False
        self.arrow.hide()
        self.restore.hide()
        self.switch.set_label('指针')
        self.handle.queue_draw()

    def toggle(self):
        self.fold()
        if self.enabled:
            self.disable()
        elif self.io.active() and self.io.capture(True):
            self.enabled = True
            self.handle.queue_draw()
            self.switch.set_label('恢复触屏')
            self.show(self.restore, 10, self.w-228)
            self.show_arrow()
        else:
            self.switch.set_label('暂不可用')
            self.menu()

    def fold(self):
        if self.dismiss_grab:
            self.io.capture(False)
            self.dismiss_grab = False
        self.menu_win.hide()
        if self.keyboard:
            self.keyboard.hide()
        self.confirm = 0
        self.exit_btn.set_label('退出应用')

    def menu(self):
        visible = self.menu_win.get_visible()
        self.fold()
        if not visible:
            if not self.enabled:
                self.dismiss_grab = self.io.capture(True)
            self.show(self.menu_win)

    def back(self):
        if self.keyboard and self.keyboard.get_visible():
            self.fold()
            return
        self.fold()
        self.io.key('Alt_L', 'Left')

    def exit(self):
        if time.monotonic() < self.confirm:
            self.disable()
            self.leave()
        else:
            self.confirm = time.monotonic()+3
            self.exit_btn.set_label('确认退出')

    def shot(self):
        self.fold()
        self.bar.hide()
        self.restore.hide()
        self.arrow.hide()
        file=Path.home()/'Pictures/Screenshots'/f'{time.time_ns()}.png'
        def save():
            try:
                if self.io.active():
                    file.parent.mkdir(parents=True, exist_ok=True)
                    sp.Popen(['gamescopectl','screenshot',str(file)],
                             env=dict(os.environ,GAMESCOPE_WAYLAND_DISPLAY='gamescope-primary'))
            except OSError:
                pass
            GLib.timeout_add(320, restore)
        def restore():
            self.show(self.bar, 6)
            if self.enabled:
                self.show(self.restore, 10, self.w-228)
                self.show_arrow()
            GLib.timeout_add(420, report)
        def report():
            if not self.io.active():return False
            try:ok=file.stat().st_size>0
            except OSError:ok=False
            text='已截图' if ok else '未确认'
            token=self.notice=object()
            self.handle.set_label(text)
            self.show(self.bar,6)
            def reset():
                if self.notice is token:
                    self.notice=None
                    self.handle.set_label('')
                    if self.bar.get_visible():self.show(self.bar,6)
                return False
            GLib.timeout_add(1350,reset)
        GLib.timeout_add(140, save)

    def insert(self, text):
        if not self.io.active():
            return
        self.fold()
        # GTK Unicode entry avoids changing either system clipboard.
        for ch in text:
            self.io.key('Control_L', 'Shift_L', 'u')
            for digit in format(ord(ch),'x'):
                self.io.key(digit)
            self.io.key('space')
        self.clear_input()
        return True


def Panel(io,width,height,leave):
    ui = runpy.run_path(str(BASE/'y700_desktop.py'), init_globals={'web':globals()})
    return ui['WebPanel'](io,width,height,leave)


def main(parent_pid, parent, browser, width, height):
    io = XInput(parent, browser)
    def leave():
        if os.getppid() == parent_pid and io.active():
            os.kill(parent_pid, signal.SIGTERM)
    panel = Panel(io,width,height,leave)
    endpoint = Path(os.environ['XDG_RUNTIME_DIR'])/f'y700-touch-{parent_pid}-{parent}.sock'
    bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    bus.bind(str(endpoint))
    def message(*_):
        action = bus.recv(64)
        if io.active():
            if action == b'keyboard':
                panel.keys()
            elif action == b'back':
                if panel.menu_win.get_visible():
                    panel.fold()
                else:
                    panel.back()
        return True
    GLib.io_add_watch(bus.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, message)
    def check():
        if os.getppid() != parent_pid:
            Gtk.main_quit()
            return False
        return True
    GLib.timeout_add(350, check)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        endpoint.unlink(missing_ok=True)
        bus.close()
        panel.fold()
        panel.disable()
        io.passthrough(restore=True)


if __name__ == '__main__':
    main(*map(int, sys.argv[1:]))
