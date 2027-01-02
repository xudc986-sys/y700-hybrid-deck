#!/usr/bin/python3
"""Y700 game-mode touch shortcuts. libinput is a read-only second listener."""
import ctypes as C
import os
from pathlib import Path
import re
import json
import urllib.request
import select
import signal
import socket
import subprocess as sp
import sys
import time

HOME = Path.home()
PANEL = '/dev/input/by-path/platform-a90000.spi-cs-0-event'
PICTURES = HOME / 'Pictures/Screenshots'
W, H = 2560, 1600
APP = 'GAMESCOPE_FOCUSED_APP'
WINDOW = 'GAMESCOPE_FOCUSED_WINDOW'
WINDOWS = 'GAMESCOPE_FOCUSABLE_WINDOWS'
HUB_ID = 4202361209


class Swipe:
    def __init__(self):
        self.active = set()
        self.paths = {}
        self.invalid = False
        self.start = self.last = -10.

    def cancel(self):
        self.invalid = True

    def event(self, kind, slot, t, x=0, y=0):
        if kind == 'down':
            if not self.active:
                self.start = t
                self.paths = {}
                self.invalid = t - self.last < .32
                self.tap = True
            if slot in self.paths or len(self.paths) >= 3 or t - self.start > .18 or len(self.active)!=len(self.paths):
                self.cancel()
            self.active.add(slot)
            self.paths[slot] = (x, y, x, y)
        elif kind == 'cancel':
            self.cancel()
            self.active.discard(slot)
        elif slot not in self.active:
            self.cancel()
        elif kind == 'move':
            x0,y0 = self.paths[slot][:2]
            if (x-x0)**2+(y-y0)**2 > 55**2:
                self.tap = False
            self.paths[slot] = (*self.paths[slot][:2], x, y)
        elif kind == 'up':
            self.active.remove(slot)
            if self.invalid or self.active or not .028 <= t - self.start <= .8:
                return
            result = self.classify(t-self.start)
            if result:
                self.last = t
            return result

    def classify(self,duration):
        paths = [(x,y,u-x,v-y) for x,y,u,v in self.paths.values()]
        if len(paths) == 1:
            x, y, dx, dy = paths[0]
            if y >= H-65 and -dy >= 310 and -dy > 2.2*abs(dx):
                return 'exit'
        elif len(paths) == 2:
            a,b = paths
            if abs(a[3]-b[3]) > 145 or abs(a[2]-b[2]) > 145:
                return
            if all(dy >= 195 and dy > 1.7*abs(dx) for _,_,dx,dy in paths):
                return 'shot'
        elif len(paths)==3 and self.tap and duration<=.42:
            return 'keyboard'


P, I, L = C.c_void_p, C.c_int, C.c_ulong


def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args
    return f


class Panel:
    """Use the same calibrated touch coordinates as Gamescope, no EVIOCGRAB."""
    def __init__(self):
        lib = C.CDLL('libinput.so.10')
        def api(name, result=P, *args):
            return bind(lib, 'libinput_'+name, result, P, *args)
        def op(path, flags, data):
            try:
                return os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            except OSError as e:
                return -e.errno
        self.op = C.CFUNCTYPE(I, C.c_char_p, I, P)(op)
        self.cl = C.CFUNCTYPE(None, I, P)(lambda fd, data: os.close(fd))
        self.callbacks = (P*2)(C.cast(self.op,P), C.cast(self.cl,P))
        self.ctx = api('path_create_context',P,P)(self.callbacks,None)
        if not self.ctx:
            raise RuntimeError('libinput unavailable')
        dev = api('path_add_device',P,C.c_char_p)(self.ctx,os.fsencode(PANEL))
        if not dev or api('device_get_name',C.c_char_p)(dev) != b'NVTCapacitiveTouchScreen':
            raise RuntimeError('expected Y700 touch panel')
        mat = (C.c_float*6)()
        api('device_config_calibration_get_matrix',I,P)(dev,mat)
        if tuple(mat) not in ((0,1,0,-1,0,1),(0,-1,1,1,0,0)):
            raise RuntimeError('unexpected touch calibration '+str(tuple(mat)))
        self.fd = api('get_fd',I)(self.ctx)
        self.dispatch = api('dispatch',I)
        self.next = api('get_event')
        self.kind = api('event_get_type',I)
        self.free = api('event_destroy',None)
        self.touch = api('event_get_touch_event')
        self.slot = api('event_touch_get_slot',I)
        self.clock = api('event_touch_get_time_usec',C.c_uint64)
        self.x = api('event_touch_get_x_transformed',C.c_double,C.c_uint)
        self.y = api('event_touch_get_y_transformed',C.c_double,C.c_uint)

    def events(self):
        if self.dispatch(self.ctx) < 0:
            raise OSError('libinput dispatch failed')
        while event := self.next(self.ctx):
            try:
                k = self.kind(event)
                if k == 2:
                    raise OSError('panel disconnected')
                if 500 <= k <= 503:
                    touch = self.touch(event)
                    xy = (self.x(touch,W), self.y(touch,H)) if k in (500,502) else ()
                    yield (('down','up','move','cancel')[k-500], self.slot(touch),
                           self.clock(touch)/1e6, *xy)
            finally:
                self.free(event)


def query(*args):
    return sp.check_output(['xprop', *args], text=True, errors='replace',timeout=1)


def foreground(overlay=False):
    data = query('-root',APP,WINDOW,WINDOWS,'GAMESCOPE_FOCUS_DISPLAY')
    rows = [list(map(int,re.findall(r'\d+',s.partition('=')[2]))) for s in data.splitlines()]
    if len(rows)!=4 or not rows[0] or not rows[1]:
        return None
    app, win = rows[0][0],rows[1][0]
    if app in (0,1,4294967295) or not win or (app==769 and not overlay):
        return None
    dpy = ':1' if rows[3][:1]==[12602] else ':0'
    for w,a,pid in zip(*[iter(rows[2])]*3):
        if w==win and a not in (0,1,769,4294967295) and (a==app or app==769) and pid>1:
            return a,win,pid,dpy


def close_window(win, display):
    # ICCCM WM_DELETE_WINDOW is a request. The app can prompt or decline.
    x = C.CDLL('libX11.so.6')
    d = bind(x,'XOpenDisplay',P,C.c_char_p)(display.encode())
    if not d:
        return
    atom = bind(x,'XInternAtom',L,P,C.c_char_p,I)
    class Message(C.Structure):
        _fields_ = [('type',I),('serial',L),('send',I),('display',P),('window',L),
                    ('message',L),('format',I),('data',C.c_long*5)]
    buf = (C.c_long*24)()
    m = Message.from_buffer(buf)
    m.type,m.display,m.window,m.format = 33,d,win,32
    m.message = atom(d,b'WM_PROTOCOLS',1)
    m.data[0] = atom(d,b'WM_DELETE_WINDOW',1)
    if m.message and m.data[0]:
        bind(x,'XSendEvent',I,P,L,I,L,P)(d,win,0,0,buf)
    bind(x,'XCloseDisplay',I,P)(d)


def ctl(*args):
    sp.run(['gamescopectl',*args],check=True,timeout=2)


def close_android(target):
    # Native Wayland windows have no WM_DELETE_WINDOW. Address only our
    # bridge by pidfd. It owns the compositor and stops its session in finally.
    app,win,pid,_ = target
    proc=Path('/proc')/str(pid)
    if app!=HUB_ID or not (win & 0x80000000):
        return False
    try:
        if (proc/'comm').read_text().strip() not in ('cage','sway'):
            return False
        parent=int(re.search(r'^PPid:\s+(\d+)',(proc/'status').read_text(),re.M)[1])
        bridge=Path('/proc')/str(parent)
        fd=os.pidfd_open(parent)
        try:
            cmd=(bridge/'cmdline').read_bytes().split(b'\0')
            sock=Path(os.environ['XDG_RUNTIME_DIR'])/f'y700-wl-{parent}'
            if (bridge.stat().st_uid!=os.getuid() or not sock.is_socket()
                    or os.fsencode(HOME/'.local/bin/y700-game-bridge.py') not in cmd
                    or not (bridge/'task'/str(parent)/'children').read_text().split().count(str(pid))
                    or foreground()!=target):
                return False
            signal.pidfd_send_signal(fd,signal.SIGTERM)
            return True
        finally:
            os.close(fd)
    except (OSError,ValueError,TypeError):
        return False


def hide_keyboard(app):
    # When the Steam keyboard overlays an app, Gamescope gives Steam focus.
    # Check both the actual route and app ID before returning to the app.
    import websocket
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with local.open('http://127.0.0.1:8080/json/list',timeout=1) as reply:
        pages=json.load(reply)
    for page in pages:
        url=page.get('webSocketDebuggerUrl','')
        if page.get('title')!='SharedJSContext' or not re.fullmatch(
                r'ws://127\.0\.0\.1:8080/devtools/page/[0-9a-fA-F]+',url):
            continue
        expr="""(()=>{const a=window.SteamUIStore?.ActiveWindowInstance;
            if(location.origin!=='https://steamloopback.host' ||
               a?.History?.location?.pathname!=='/keyboard' ||
               !a.VirtualKeyboardManager?.IsShowingVirtualKeyboard?.Value ||
               (a.MainRunningAppID>>>0)!==%d) return false;
            a.NavigateToRunningApp(true);return true;})()""" % app
        ws=websocket.create_connection(url,timeout=1,suppress_origin=True,http_no_proxy=['127.0.0.1'])
        try:
            ws.send(json.dumps({'id':1,'method':'Runtime.evaluate',
                                'params':{'expression':expr,'returnByValue':True}}))
            return json.loads(ws.recv())['result']['result'].get('value',False)
        finally:
            ws.close()


def bili_action(action, target):
    # Only the Bilibili search panel listens on the address for this Sway PID.
    # Its GTK main loop owns the search dialog and all layer transitions.
    _, win, pid, _ = target
    if action not in ('keyboard', 'exit') or not (win & 0x80000000):
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.settimeout(.15)
            s.sendto(action.encode(), str(Path(os.environ['XDG_RUNTIME_DIR']) /
                                          f'y700-bili-{pid}.sock'))
        return True
    except OSError:
        return False


def touch_action(action, target):
    """Only the corresponding foreground shell can opt in to the new gestures."""
    app, win, pid, display = target
    if action not in ('exit', 'outer-edge', 'two-finger', 'keyboard'):
        return False
    if win & 0x80000000:
        if app != HUB_ID or action == 'keyboard':
            return False
        if not hasattr(os, 'getuid'):
            return False
        path = bytes(1) + f'y700-frame-{os.getuid()}-{pid}'.encode()
    elif display == ':0':
        path = str(Path(os.environ.get('XDG_RUNTIME_DIR', '/run/user')) / f'y700-touch-{pid}-{win}.sock')
    else:
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.settimeout(.12)
            s.sendto({'exit': b'back', 'keyboard': b'keyboard'}.get(action, b'skip'), path)
        return True
    except (FileNotFoundError, ConnectionRefusedError):
        return False
    except OSError:
        # A busy toolbar must not turn a back gesture into a window close.
        return True


def gesture_name(action, swipe):
    if action == 'shot':
        return 'two-finger'
    if action == 'exit' and abs(next(iter(swipe.paths.values()))[0] - W/2) > 170:
        return 'outer-edge'
    return action


def perform(action, target):
    if not target or foreground(overlay=action=='hide')!=target:
        return
    app,win,pid,display = target
    if touch_action(action, target):
        return
    action = {'outer-edge':'exit', 'two-finger':'shot'}.get(action, action)
    if bili_action(action, target):
        return
    if action == 'shot':
        PICTURES.mkdir(parents=True,exist_ok=True)
        dest = PICTURES / (time.strftime('Y700-%Y%m%d-%H%M%S-')+str(time.time_ns()%10**9)+'.png')
        ctl('screenshot',str(dest))
    elif action == 'keyboard':
        sp.run(['steam','steam://open/keyboard'],timeout=5,check=True,
               stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    elif action=='hide':
        hide_keyboard(app)
    elif action=='exit':
        if win & 0x80000000:
            close_android(target)
            return
        props = query('-display',display,'-id',str(win),'WM_PROTOCOLS','WM_CLASS','_NET_WM_PID')
        own = re.search(r'_NET_WM_PID\(CARDINAL\) = (\d+)',props)
        if (own and int(own[1])!=pid) or foreground()!=target:
            return
        if 'WM_DELETE_WINDOW' in props:
            close_window(win,display)


def listen():
    panel = Panel()
    swipe = Swipe()
    spy = sp.Popen(['stdbuf','-oL','xprop','-spy','-root',APP,WINDOW,WINDOWS],
                   stdout=sp.PIPE,bufsize=0)
    target = None
    worker = None
    try:
        while True:
            ready,_,_ = select.select([panel.fd,spy.stdout],[],[])
            if spy.stdout in ready:
                if not os.read(spy.stdout.fileno(),65536):
                    raise OSError('lost Gamescope display')
                new = foreground()
                if new!=target:
                    swipe.cancel()
                    if bool(new)!=bool(target):
                        ctl('touch_gesture_edge_zone','0' if new else '0.07')
                    target = new
            if panel.fd in ready:
                for event in panel.events():
                    action = swipe.event(*event)
                    if (target and target[0]==HUB_ID and len(swipe.paths)>1
                            and event[0] in ('down','up')):
                        # GTK may emit a tile click for the first finger.
                        (Path(os.environ['XDG_RUNTIME_DIR'])/'y700-hub-multi').touch()
                    if not action or (worker is not None and worker.poll() is None):
                        continue
                    dest = target
                    if dest:
                        action = gesture_name(action, swipe)
                    if not dest and action in ('keyboard','exit'):
                        action,dest = 'hide',foreground(overlay=True)
                    if dest:
                        worker = sp.Popen([sys.executable,'-I','-B',__file__,action,
                                           *map(str,dest)])
    finally:
        spy.terminate()
        spy.wait(timeout=2)


if __name__ == '__main__':
    os.environ.update(DISPLAY=':0',GAMESCOPE_WAYLAND_DISPLAY='gamescope-primary')
    if len(sys.argv)==1:
        listen()
    elif sys.argv[1]=='probe':
        panel = Panel()
        print('panel ready',panel.fd,list(panel.events()),foreground())
    else:
        perform(sys.argv[1],(*map(int,sys.argv[2:5]),sys.argv[5]))
