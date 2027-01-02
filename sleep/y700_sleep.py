#!/usr/bin/python3
"""One control for the paired Windows desktop. Probing never changes power state."""
import base64
import hashlib
import hmac
import math
import os
from pathlib import Path
import secrets
import socket
import time

PORT = 41974
CONFIG = Path.home()/'.config/y700-sleep'
clock = lambda: time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time,'CLOCK_BOOTTIME') else time.monotonic()


def packet(key, kind, ident, data='-'):
    body = f'Y7.1 {kind} {ident} {data}'.encode('ascii')
    return body + b' ' + base64.b64encode(hmac.digest(key, body, hashlib.sha256))


def parse(key, wire):
    body, _, tag = wire.rpartition(b' ')
    if not hmac.compare_digest(tag, base64.b64encode(hmac.digest(key, body, hashlib.sha256))):
        return
    parts = body.decode('ascii', 'replace').split(' ')
    if len(parts)==4 and parts[0]=='Y7.1':
        return tuple(parts[1:])


class Remote:
    def __init__(self, key, hosts, port=PORT):
        if len(key)!=32:
            raise ValueError('Invalid pairing')
        self.key, self.hosts, self.port = key, hosts, port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.next_probe = 0
        self.last = self.started = clock()
        self.state = 'checking'
        self.pending = {}
        self.action = self.grant = self.address = None
        self.until = 0

    def send(self, address, *args):
        try:
            self.sock.sendto(packet(self.key, *args), address)
            return True
        except OSError:
            return False

    def click(self):
        now = clock()
        if self.state!='ready' or not self.grant or now-self.last>2.8:
            return False
        ident, token = self.grant
        self.state, self.action, self.until = 'sending', ident, now+5
        self.grant = None
        self.pending.clear()
        if not self.send(self.address, 'hibernate', ident, token):
            self.state, self.until = 'failed', now+2
        return True

    def receive(self, wire, src, now):
        decoded = parse(self.key, wire)
        if not decoded or src[1]!=self.port:
            return
        kind, ident, token = decoded
        if kind in ('ready','busy'):
            if ident not in self.pending or now-self.pending[ident]>2:
                return
            del self.pending[ident]
            if kind=='busy':
                self.state, self.until = 'sent', now+4
            elif now>=self.until or self.state in ('asleep','requested'):
                self.grant, self.last, self.address = (ident,token),now,src
                self.state, self.action, self.until = 'ready',None,0
        elif ident==self.action and src==self.address:
            if kind=='suspending':
                self.state, self.until, self.action = 'asleep', 0, None
            elif kind in ('sent','failed','simulated'):
                self.state, self.until = kind, now+(4 if kind=='sent' else 2)

    def tick(self):
        now = clock()
        for _ in range(24):
            try:
                wire, src = self.sock.recvfrom(512)
            except OSError:
                break
            self.receive(wire,src,now)
        if self.state in ('ready','checking') and now-self.last>2.8:
            self.state = 'offline'
        if self.until and now>=self.until:
            self.state = 'requested' if self.state=='sent' else 'offline'
            self.until = 0
        if now>=self.next_probe:
            self.pending = {k:v for k,v in self.pending.items() if now-v<2}
            ident = secrets.token_hex(16)
            self.pending[ident] = now
            if self.address and self.state not in ('offline','asleep','requested'):
                self.send(self.address,'probe',ident)
            else:
                for host in self.hosts:
                    self.send((host,self.port),'probe',ident)
            self.next_probe = now+(2 if self.state in ('offline','asleep','requested') else 0.85)
        return self.state


labels = {
    'checking': ('正在连接', '检测电脑状态'),
    'ready': ('一键休眠', '电脑在线'),
    'sending': ('正在发送', '请稍候'),
    'sent': ('正在休眠', '电脑已接收'),
    'requested': ('休眠已请求', '电脑已离线'),
    'asleep': ('已休眠', '电脑已响应'),
    'previous': ('电脑离线', '上次已休眠'),
    'offline': ('电脑离线', '无法确认状态'),
    'failed': ('休眠失败', '正在重连'),
    'simulated': ('测试成功', '未执行休眠')
}


def main():
    import gi
    gi.require_version('Gtk','3.0')
    gi.require_version('Gdk','3.0')
    gi.require_version('PangoCairo','1.0')
    from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo
    import cairo
    remote = Remote((CONFIG/'pair.key').read_bytes(),
                    [(CONFIG/'host').read_text().strip()])
    record = CONFIG/'last-suspend'
    previous_sleep = record.is_file() and 0 <= time.time()-record.stat().st_mtime < 86400
    win = Gtk.Window(title='电脑休眠')
    win.set_default_size(520, 500)
    win.set_position(Gtk.WindowPosition.CENTER)
    game = bool(os.environ.get('SteamAppId') or os.environ.get('SteamGameId') or os.environ.get('Y700_FULLSCREEN'))
    if game:
        win.set_decorated(False)
        win.fullscreen()
    win.connect('destroy', Gtk.main_quit)
    area = Gtk.DrawingArea()
    area.set_can_focus(True)
    win.add(area)
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                    Gdk.EventMask.BUTTON1_MOTION_MASK | Gdk.EventMask.TOUCH_MASK)
    pressed = menu = False
    down = None
    fingers = set()
    last_back = last_touch = -10

    def geom():
        w,h = area.get_allocated_width(),area.get_allocated_height()
        return w/2,h/2,min(w,h)*.292

    def draw(widget, c):
        x,y,r = geom()
        if not r:
            return
        active = remote.state=='ready'
        c.save()
        c.translate(x,y)
        c.scale(r/160,r/160)
        bg = cairo.RadialGradient(0,0,110,0,0,400)
        bg.add_color_stop_rgb(0, *([.075,.146,.221] if active else [.087,.107,.136]))
        bg.add_color_stop_rgb(1,.028,.039,.066)
        c.set_source(bg)
        c.paint()
        if pressed:
            c.scale(.964,.964)
        def circle(x,y,r):
            c.arc(x,y,r,0,math.tau)
        c.set_source_rgba(.43,.78,1,.13 if active else .05)
        c.set_line_width(1)
        circle(0,0,172)
        c.stroke()
        face = cairo.LinearGradient(-70,-155,70,155)
        face.add_color_stop_rgb(0,*([.22,.59,.96] if active else [.225,.25,.29]))
        face.add_color_stop_rgb(1,*([.10,.30,.74] if active else [.125,.145,.18]))
        c.set_source(face)
        circle(0,0,159)
        c.fill_preserve()
        c.set_line_width(1.5)
        c.set_source_rgba(.78,.90,1,.52 if active else .16)
        c.stroke()
        c.set_source_rgba(.97,.99,1,1 if active else .61)
        # Crescent and a single four-point star.
        c.move_to(0,-96)
        c.curve_to(-52,-97,-58,-24,-6,-21)
        c.curve_to(13,-20,28,-32,32,-47)
        c.curve_to(0,-36,-21,-73,0,-96)
        c.fill()
        for a,b in [(20,-95),(23,-83),(35,-80),(23,-77),(20,-65),(17,-77),(5,-80),(17,-83)]:
            c.line_to(a,b)
        c.close_path()
        c.fill()
        def line(text, size, cy, bold):
            layout = PangoCairo.create_layout(c)
            font = Pango.FontDescription('Noto Sans CJK SC')
            font.set_absolute_size(size*Pango.SCALE)
            font.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
            layout.set_font_description(font)
            layout.set_text(text,-1)
            _,box = layout.get_pixel_extents()
            c.move_to(-box.width/2-box.x,cy-box.height/2-box.y)
            PangoCairo.show_layout(c,layout)
        title,sub = labels['previous' if remote.state=='offline' and previous_sleep else remote.state]
        line(title,36,25,True)
        c.set_source_rgba(.93,.97,1,.84 if active else .59)
        line(sub,19,79,False)
        c.restore()
        # Same visual size and enlarged touch target as the other Armada apps.
        scale = ui_scale()
        c.translate(x,2*y)
        c.scale(scale,scale)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        def pill(cx,cy,width,height,color):
            c.set_source_rgba(*color)
            c.set_line_width(height)
            c.move_to(cx-(width-height)/2,cy)
            c.line_to(cx+(width-height)/2,cy)
            c.stroke()
        pill(0,-33,156,14,(.89,.92,.96,.94))
        if menu:
            for cx,width,text in [(-96,252,'返回 Steam' if game else '退出应用'),(136,172,'收起')]:
                pill(cx,-141,width,98,(.15,.22,.32,1))
                c.save()
                c.translate(cx,0)
                c.set_source_rgb(.95,.97,1)
                line(text,33,-141,True)
                c.restore()

    def ui_scale():
        x,y,_ = geom()
        return max(.55,min(x/850,y/600,1.5))

    def hit(px,py):
        x,y,r = geom()
        s=ui_scale()
        u,v=(px-x)/s,(2*y-py)/s
        if abs(u)<=102 and 0<=v<=82:
            return 'bar'
        if menu:
            if 92<=v<=190 and -222<=u<=30:
                return 'leave'
            return 'fold'
        if math.hypot(px-x,py-y)<=r and remote.state=='ready':
            return 'power'
        return 'blank'

    def cancel(*_):
        nonlocal pressed,down
        pressed,down=False,None
        area.queue_draw()

    def back():
        nonlocal menu,last_back
        if clock()-last_back<.38:
            return False
        last_back=clock()
        cancel()
        if menu:
            menu=False
        else:
            win.destroy()
        return False

    def pointer(kind,px,py):
        nonlocal down,pressed,menu
        if kind=='down':
            target=hit(px,py)
            down=(px,py,target,clock(),0)
            pressed=target=='power'
        elif down:
            x0,y0,target,stamp,travel=down
            travel=max(travel,math.hypot(px-x0,py-y0))
            down=x0,y0,target,stamp,travel
            x,y,_=geom()
            s=ui_scale()
            if travel>32*s:
                pressed=False
            if kind=='up':
                swipe=(abs(x0-x)<=170*s and 2*y-y0<115*s and y0-py>125*s
                       and abs(px-x0)<.85*(y0-py))
                tap=travel<=32*s and clock()-stamp<1.3 and hit(px,py)==target
                activate=pressed and tap and not menu
                cancel()
                if swipe:
                    return back()
                if tap:
                    if target=='bar':
                        menu=not menu
                    elif target=='fold':
                        menu=False
                    elif target=='leave':
                        win.destroy()
                        return
                    elif activate:
                        remote.click()
        area.queue_draw()

    def touch(_,e):
        nonlocal last_touch
        last_touch=clock()
        seq=e.get_event_sequence()
        if e.type==Gdk.EventType.TOUCH_BEGIN:
            fingers.add(seq)
            if len(fingers)==1:
                pointer('down',e.x,e.y)
            else:
                cancel()
        elif e.type==Gdk.EventType.TOUCH_UPDATE and len(fingers)==1:
            pointer('move',e.x,e.y)
        else:
            if e.type in (Gdk.EventType.TOUCH_CANCEL,Gdk.EventType.TOUCH_END):
                fingers.discard(seq)
                if e.type==Gdk.EventType.TOUCH_END and not fingers:
                    pointer('up',e.x,e.y)
                else:
                    cancel()
        return True

    def mouse(_,e,kind):
        if not fingers and clock()-last_touch>.4 and (kind=='move' or e.button==1):
            pointer(kind,e.x,e.y)
        return True

    def update():
        nonlocal pressed,previous_sleep
        previous = remote.state
        if remote.tick()!=previous:
            if remote.state=='asleep':
                record.touch()
                previous_sleep = True
            elif remote.state=='ready' and record.exists():
                record.unlink(missing_ok=True)
                previous_sleep = False
            pressed = False
            area.queue_draw()
        return True

    def key(_,e):
        if e.keyval in (Gdk.KEY_Escape,Gdk.KEY_BackSpace,Gdk.KEY_Back):
            back()
            return True
    win.connect('key-press-event',key)
    def blur(*_):
        fingers.clear()
        cancel()
    win.connect('focus-out-event',blur)
    area.connect('draw',draw)
    area.connect('touch-event',touch)
    area.connect('button-press-event',mouse,'down')
    area.connect('motion-notify-event',mouse,'move')
    area.connect('button-release-event',mouse,'up')
    update()
    GLib.timeout_add(90,update)
    win.show_all()
    endpoint=bus=None
    if game and os.environ.get('DISPLAY')==':0':
        import runpy
        import threading
        gi.require_version('GdkX11','3.0')
        from gi.repository import GdkX11
        xid=win.get_window().get_xid()
        endpoint=Path(os.environ['XDG_RUNTIME_DIR'])/f'y700-touch-{os.getpid()}-{xid}.sock'
        bus=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        bus.bind(str(endpoint))
        def message(*_):
            if bus.recv(32)==b'back' and win.is_active():
                back()
            return True
        GLib.io_add_watch(bus.fileno(),GLib.PRIORITY_DEFAULT,GLib.IO_IN,message)
        keys=Path.home()/'.local/bin/y700-keys.py'
        if keys.is_file():
            def pad(action):
                if action=='B':
                    GLib.idle_add(lambda: win.is_active() and back())
            watch=runpy.run_path(str(keys))['watch']
            threading.Thread(target=watch,args=(pad,),daemon=True).start()
    try:
        Gtk.main()
    finally:
        if bus:
            bus.close()
            endpoint.unlink(missing_ok=True)


if __name__=='__main__':
    main()
