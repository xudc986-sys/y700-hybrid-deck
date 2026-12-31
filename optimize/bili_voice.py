"""A push-to-talk button for wiliwili's Chinese search dialog in a private Sway."""
import array
import ctypes as C
import json
import math
import os
from pathlib import Path
import runpy
import select
import signal
import socket
import subprocess as sp
import sys
import threading
import time
import wave

BASE = Path(__file__).resolve().parent
MODEL = BASE / 'sherpa-onnx-zipformer-ctc-small-zh-int8-2025-07-16'
ASR = BASE / 'sherpa-onnx-v1.12.23-linux-aarch64-shared-cpu/bin/sherpa-onnx-offline'
RATE = 16000


def recognize(samples):
    # No recordings or transcriptions on disk.
    with os.fdopen(os.memfd_create('voice.wav'), 'w+b') as data:
        with wave.open(data, 'wb') as out:
            out.setparams((1, 2, RATE, 0, 'NONE', ''))
            out.writeframes(samples)
        data.flush()
        data.seek(0)
        fd = data.fileno()
        result = sp.run([ASR, '--num-threads=4', '--tokens='+str(MODEL/'tokens.txt'),
                         '--zipformer-ctc-model='+str(MODEL/'model.int8.onnx'),
                         f'/proc/self/fd/{fd}'], pass_fds=(fd,), timeout=14,
                        stdout=sp.PIPE, stderr=sp.STDOUT, check=True)
        for line in result.stdout.decode('utf8', 'replace').splitlines():
            if line.startswith('{') and '"text"' in line:
                return json.loads(line)['text'].strip()[:32]
    raise ValueError('missing recognition result')


def listen(stop, cancel, level):
    raw = bytearray()
    heard = 0
    last = 0
    with sp.Popen(['parec', '--raw', '--format=s16le', '--channels=1',
                   '--rate=16000', '--latency-msec=50', '--client-name=Y700-BiliVoice'],
                  env=dict(os.environ, LC_ALL='C.UTF-8'),
                  stdout=sp.PIPE, stderr=sp.DEVNULL) as proc:
        try:
            end = time.monotonic()+10
            while not stop.is_set() and not cancel.is_set() and time.monotonic()<end:
                if not select.select([proc.stdout], [], [], .1)[0]:
                    continue
                b = os.read(proc.stdout.fileno(), 3200)
                if not b:
                    raise OSError('mic')
                raw.extend(b)
                frames = array.array('h', b)
                rms = math.sqrt(sum(x*x for x in frames)/max(1,len(frames)))
                level(min(1., rms/2500))
                if rms > 170:
                    heard += len(frames)
                    last = len(raw)
                if heard > RATE*.14 and len(raw)-last > RATE*2*1.1:
                    break
                if not heard and len(raw) > RATE*2*5:
                    break
        finally:
            proc.terminate()
    if not raw and not (stop.is_set() or cancel.is_set()):
        raise OSError('mic')
    return bytes(raw) if heard > RATE*.08 else b''


def ui(sway_pid):
    import gi
    for lib in ('Gdk', 'Gtk', 'GdkX11'):
        gi.require_version(lib, '3.0')
    gi.require_version('GtkLayerShell','0.1')
    from gi.repository import Gtk, Gdk, GdkX11, GLib, GtkLayerShell as Layer
    from PIL import Image, ImageChops
    display = os.environ['DISPLAY']
    if display in (':0', ':1') or not display.startswith(':'):
        raise RuntimeError('Expected a private Xwayland display')
    private = Gdk.Display.open(display)
    assert isinstance(private, GdkX11.X11Display)
    cb = Gtk.Clipboard.get_for_display(private, Gdk.SELECTION_CLIPBOARD)
    x = C.CDLL('libX11.so.6')
    xt = C.CDLL('libXtst.so.6')
    x.XOpenDisplay.restype = C.c_void_p
    d = C.c_void_p(x.XOpenDisplay(display.encode()))
    assert d.value
    def press(code, down, delay=0):
        xt.XTestFakeKeyEvent(d, code, down, delay)
        x.XFlush(d)

    os.environ['DISPLAY'] = ':0'
    gest = runpy.run_path(str(Path.home()/'.local/bin/y700-gestures.py'))
    def active():
        try:
            target = gest['foreground']()
            return bool(target and target[2]==sway_pid)
        except (OSError, sp.SubprocessError):
            return False

    # Only compare the small fixed title, never inspect the contents of the field.
    title = Image.open(BASE/'search-title.png').convert('L')
    empty = Image.open(BASE/'empty.png').convert('L')
    def cleared():
        w = private.get_default_screen().get_active_window()
        p = Gdk.pixbuf_get_from_window(w,1855,340,100,56)
        mode = 'RGBA' if p.get_has_alpha() else 'RGB'
        im = Image.frombytes(mode,empty.size,bytes(p.get_pixels()),'raw',mode,p.get_rowstride())
        hist = ImageChops.difference(im.convert('L'),empty).histogram()
        return sum(i*n for i,n in enumerate(hist)) < 3800
    def dialog():
        window = private.get_default_screen().get_active_window()
        if not window or (window.get_width(), window.get_height()) != (2560,1600):
            return False
        p = Gdk.pixbuf_get_from_window(window,1030,88,500,78)
        if p is None:
            return False
        mode = 'RGBA' if p.get_has_alpha() else 'RGB'
        im = Image.frombytes(mode,title.size,bytes(p.get_pixels()),'raw',mode,p.get_rowstride())
        mask = im.convert('L').point(lambda x: 255 if x>=160 else 0)
        return ImageChops.difference(mask,title).histogram()[255] < 1050

    win = Gtk.Window()
    Layer.init_for_window(win)
    Layer.set_namespace(win,'y700-voice')
    Layer.set_layer(win,Layer.Layer.OVERLAY)
    Layer.set_keyboard_mode(win,Layer.KeyboardMode.NONE)
    Layer.set_anchor(win,Layer.Edge.TOP,True)
    Layer.set_margin(win,Layer.Edge.TOP,558)
    css = Gtk.CssProvider()
    css.load_from_data(b"""
    window {background:transparent;}
    box.panel {background:#142536; border:2px solid #557089; border-radius:32px; padding:16px 22px;}
    button {background:#ec5186; color:white; border:0; border-radius:22px;
            min-height:78px; padding:0 32px; box-shadow:none; text-shadow:none;}
    button:active {background:#c5376a;}
    button.cancel {background:#344d66;}
    label {font-family:'Noto Sans CJK SC',sans-serif; font-size:31px; font-weight:600;}
    label.hint {color:#d4e6f4; font-weight:400; font-size:27px;}
    progressbar trough {background:#344d66; border:0; min-height:7px;}
    progressbar progress {background:#62e1c6; min-height:7px; border:0;}
    button.type {background:#23677c;}
    box.keys {background:#101f30; padding:20px 24px; border-radius:28px; border:2px solid #466582;}
    .keys button {background:#344960; padding:0; border-radius:17px;}
    .keys button label {font-size:37px;}
    .keys button.candidate {background:#20364a; color:#a3f2e0;}
    .keys button.aux {background:#245d73;}
    .keys button.submit {background:#e24981;}
    .keys button:disabled {opacity:.48;}
    .keys button:active {background:#df5184;}
    .keys label.preview {font-size:36px; color:white;}
    """)
    Gtk.StyleContext.add_provider_for_screen(win.get_screen(),css,600)
    frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
    win.add(frame)
    box = Gtk.Box(spacing=24)
    box.set_halign(Gtk.Align.CENTER)
    box.get_style_context().add_class('panel')
    frame.add(box)
    speak = Gtk.Button()
    inner = Gtk.Box(spacing=12)
    inner.set_valign(Gtk.Align.CENTER)
    icon = Gtk.Image.new_from_icon_name('audio-input-microphone-symbolic',Gtk.IconSize.DIALOG)
    icon.set_pixel_size(38)
    inner.add(icon)
    label = Gtk.Label()
    inner.add(label)
    speak.add(inner)
    box.add(speak)
    status = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
    status.set_valign(Gtk.Align.CENTER)
    hint = Gtk.Label()
    hint.get_style_context().add_class('hint')
    status.add(hint)
    bar = Gtk.ProgressBar()
    status.add(bar)
    box.add(status)
    cancel = Gtk.Button(label='取消')
    cancel.get_style_context().add_class('cancel')
    box.add(cancel)
    typed = Gtk.Button(label='中文键盘')
    typed.get_style_context().add_class('type')
    box.add(typed)
    back = Gtk.Button(label='返回')
    back.get_style_context().add_class('cancel')
    box.add(back)
    frame.show_all()
    def fold(*_):
        keys.hide()
        typed.set_label('中文键盘')
        win.resize(1,1)
    def toggle(*_):
        if keys.get_visible():
            fold()
        elif dialog() and active():
            keys.show()
            typed.set_label('收起键盘')
    def submit(text):
        nonlocal current
        if active() and dialog() and state not in ('listen','busy'):
            fold()
            current=(threading.Event(),threading.Event())
            finish(current,text,'')
    keys,clear_keys=runpy.run_path(str(BASE/'bili_pinyin.py'))['keyboard'](Gtk,frame,submit,fold)
    typed.connect('clicked',toggle)
    state = 'idle'
    current = None
    def update(phase, info):
        nonlocal state
        state=phase
        label.set_text(dict(idle='语音搜索',listen='说完了',busy='识别中',done='重新说')[phase])
        hint.set_text(info)
        bar.set_visible(phase=='listen')
        cancel.set_visible(phase in ('listen','busy'))
        speak.set_sensitive(phase!='busy')
        typed.set_visible(phase not in ('listen','busy'))
    def reset(*_):
        nonlocal current
        if current:
            current[1].set()
        current=None
        fold()
        clear_keys()
        update('idle','点击后说出关键词')
    def finish(job, text, msg):
        if current is not job or job[1].is_set() or not active() or not dialog():
            return
        if not text:
            update('idle',msg)
            return
        # Clear an earlier query and paste only in this isolated Xwayland.
        update('busy','正在填入搜索框')
        def insert(count=0):
            if current is not job or job[1].is_set() or not dialog() or not active():
                if current is job:
                    reset()
                return False
            if not cleared():
                if count>=44:
                    update('idle','请先清空搜索框，再点语音搜索')
                    return False
                press(22,1)
                def release():
                    press(22,0)
                    GLib.timeout_add(50,insert,count+1)
                GLib.timeout_add(50,release)
            else:
                cb.set_text(text,-1)
                private.flush()
                press(37,1)
                press(55,1)
                press(55,0,70)
                press(37,0,30)
                update('done','核对上方文字，点「确定」搜索')
            return False
        insert()
    def worker(job):
        stop, abort=job
        def level(value):
            if current is job:
                bar.set_fraction(value)
        try:
            audio=listen(stop,abort,lambda v:GLib.idle_add(level,v))
        except OSError:
            GLib.idle_add(finish,job,'','麦克风不可用，请重试')
            return
        if abort.is_set():
            return
        if not audio:
            GLib.idle_add(finish,job,'','没听清，请靠近麦克风重试')
            return
        def busy():
            if current is job:
                update('busy','正在本机识别')
        GLib.idle_add(busy)
        try:
            text=recognize(audio)
        except (ValueError,OSError,sp.SubprocessError):
            GLib.idle_add(finish,job,'','识别失败，请重试')
            return
        GLib.idle_add(finish,job,text,'没有识别到关键词，请重试')
    def start(*_):
        nonlocal current
        if state=='listen':
            current[0].set()
        elif state!='busy' and dialog() and active():
            fold()
            current=(threading.Event(),threading.Event())
            bar.set_fraction(0)
            update('listen','请说话，停顿后自动结束')
            threading.Thread(target=worker,args=(current,),daemon=True).start()
    pending_open = 0.
    closing_until = 0.
    def navigate(action):
        nonlocal pending_open,closing_until
        if time.monotonic()<closing_until or not active():
            return
        if action=='keyboard':
            if state in ('listen','busy'):
                reset()
            if dialog():
                if not win.get_visible():
                    win.show()
                toggle()
            else:
                pending_open=time.monotonic()+.65
            return
        if action!='exit':
            return
        pending_open=0.
        if state in ('listen','busy'):
            reset()
        elif keys.get_visible():
            fold()
        elif dialog():
            closing_until=time.monotonic()+1.05
            reset()
            win.hide()
            press(9,1)
            press(9,0,145)
            def retry_back():
                # Some GLFW frames miss the key during focus changes. Only
                # use the native Back control if the same dialog is still up.
                if active() and dialog():
                    xt.XTestFakeMotionEvent(d,-1,1600,442,0)
                    xt.XTestFakeButtonEvent(d,1,1,90)
                    xt.XTestFakeButtonEvent(d,1,0,115)
                    x.XFlush(d)
                return False
            GLib.timeout_add(605,retry_back)
        elif not win.get_visible():
            sp.Popen([Path.home()/'.local/lib/y700-frame/usr/bin/swaymsg',
                      '[class="^wiliwili$"] kill'],stdout=sp.DEVNULL)
    back.connect('clicked',lambda *_:navigate('exit'))
    endpoint=Path(os.environ['XDG_RUNTIME_DIR'])/f'y700-bili-{sway_pid}.sock'
    incoming=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
    incoming.setblocking(False)
    if endpoint.is_socket():
        endpoint.unlink()
    incoming.bind(str(endpoint))
    def on_message(*_):
        try:
            navigate(incoming.recv(20).decode('ascii','ignore'))
        except (OSError,sp.SubprocessError):
            pass
        return True
    GLib.io_add_watch(incoming.fileno(),GLib.PRIORITY_DEFAULT,GLib.IO_IN,on_message)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,signal.SIGTERM,Gtk.main_quit)
    last_overlay_check=0.
    def tick():
        nonlocal pending_open,last_overlay_check
        if time.monotonic()<closing_until:
            return True
        shown=dialog()
        if shown and active():
            if not win.get_visible():
                reset()
                win.show()
            if pending_open>time.monotonic():
                pending_open=0.
                if not keys.get_visible():
                    toggle()
        elif shown and time.monotonic()-last_overlay_check>2:
            last_overlay_check=time.monotonic()
            # A separate Steam keyboard can also be raised by a controller.
            # Only dismiss the actual /keyboard overlay for our own app.
            try:
                t=gest['foreground'](overlay=True)
                if t and t[2]==sway_pid and not active() and gest['hide_keyboard'](t[0]):
                    pending_open=time.monotonic()+1.8
            except Exception:
                pass
            if state=='listen':
                reset()
        elif win.get_visible():
            reset()
            cb.clear()
            win.hide()
        return True
    speak.connect('clicked',start)
    cancel.connect('clicked',reset)
    GLib.timeout_add(260,tick)
    try:
        Gtk.main()
    finally:
        incoming.close()
        endpoint.unlink(missing_ok=True)


if __name__=='__main__':
    ui(int(sys.argv[1]))
