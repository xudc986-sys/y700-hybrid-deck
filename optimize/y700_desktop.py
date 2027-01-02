#!/usr/bin/python3
"""Window-scoped Y700 desktop touch controls. The monitor never reads application text."""
import ctypes as C
import os
from pathlib import Path
import runpy
import select
import signal
import socket
import subprocess as sp
import sys
import time

BASE = Path(__file__).resolve().parent
HOME = Path.home()
RUNTIME = Path(os.environ['XDG_RUNTIME_DIR'])
ROOT = HOME/'.local/bin'
APPS = {
    2521164509: Path('/usr/bin/dolphin'),
    2819444791: Path('/usr/bin/kdeconnect-app'),
    2829008350: HOME/'.local/share/flatpak/app/io.github.peazip.PeaZip/current/active/files/peazip/peazip',
    2555791191: HOME/'.local/opt/flclash-root/usr/share/FlClash/FlClash',
    3528792134: HOME/'.local/opt/chatgpt-root/usr/lib/chatgpt/ChatGPT',
    4175875793: HOME/'.local/opt/workbuddy-root/opt/WorkBuddy/workbuddy',
}
if __name__=='__main__':os.environ.update(DISPLAY=':0', GDK_BACKEND='x11', GDK_SCALE='1', GDK_DPI_SCALE='1')
gest = runpy.run_path(str(ROOT/'y700-gestures.py'))


def verified(target):
    if not target:
        return False
    app, win, pid, display = target
    if app not in APPS or display != ':0' or win & 0x80000000:
        return False
    try:
        exe = Path(f'/proc/{pid}/exe')
        if not exe.samefile(APPS[app]):return False
        owner=gest['query']('-id',str(win),'_NET_WM_PID').split()[-1]
        if owner==str(pid):return True
        # GTK inside PeaZip's Flatpak publishes its PID in the inner namespace.
        if app!=2829008350:return False
        info=(exe.parent/'root/.flatpak-info').read_text().splitlines()
        status=(exe.parent/'status').read_text().splitlines()
        pids=next((s.split()[1:] for s in status if s.startswith('NSpid:')),[])
        return ('name=io.github.peazip.PeaZip' in info and len(pids)>1
                and pids[0]==str(pid) and pids[-1]==owner)
    except (OSError, IndexError, sp.SubprocessError):
        return False


def monitor():
    watcher = sp.Popen(['stdbuf','-oL','xprop','-spy','-root',gest['APP'],gest['WINDOW'],
                        gest['WINDOWS'],'GAMESCOPE_FOCUS_DISPLAY'],stdout=sp.PIPE)
    proc = current = None
    def stop():
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(1.2)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        if current:
            (RUNTIME/f'y700-touch-{current[2]}-{current[1]}.sock').unlink(missing_ok=True)
    def shutdown(*_):
        raise SystemExit
    signal.signal(signal.SIGTERM, shutdown)
    try:
        while True:
            if select.select([watcher.stdout], [], [], 2 if proc else 15)[0]:
                if not os.read(watcher.stdout.fileno(),65536):
                    raise OSError('Gamescope display ended')
            elif not proc:
                continue
            target = gest['foreground']()
            if proc and proc.poll() is None and current == target:
                continue
            stop()
            proc = current = None
            if verified(target):
                current = target
                proc = sp.Popen([sys.executable,'-I','-B','-u',__file__,'attach',
                                 *map(str,target[:3])])
                time.sleep(.16)
    finally:
        stop()
        watcher.terminate()
        watcher.wait(2)


if __name__ == '__main__' and len(sys.argv)==1:
    monitor()
    sys.exit()

web = globals().get('web') or runpy.run_path(str(BASE/'y700_touch.py'))
Gtk, Gdk, GLib = (web[k] for k in ('Gtk','Gdk','GLib'))
bind, x, P, I, U = (web[k] for k in ('bind','x','P','I','U'))
bind(x, 'XGetGeometry', I, P,U,P,P,P,P,P,P,P)
bind(x, 'XGetSelectionOwner', U, P,U)


def geometry(io):
    left, top, w, h = I(), I(), I(), I()
    if not x.XGetGeometry(io.d,io.parent,C.byref(U()),C.byref(left),C.byref(top),
                          C.byref(w),C.byref(h),C.byref(I()),C.byref(I())):
        return None
    return left.value,top.value,w.value,h.value


class Desktop(web['PanelBase']):
    def __init__(self, io, w, h, leave):
        self.scale = min(1., w/2120, h/1480)
        self.s = lambda v: max(1, round(v*self.scale))
        self.tiles = {}
        self.routes = {}
        self.scrolling = False
        self.scroll = {}
        self.clip = None
        self.wheel_pending = 0
        self.wheel_timer = 0
        self.top = True
        super().__init__(io,w,h,leave)
        css = Gtk.CssProvider()
        css.load_from_data(("""
            * {font-size:%dpx;}
            button {padding:0 %dpx; border-radius:%dpx;}
            button.handle {border-radius:%dpx;}
            button.scroll {background:#ffca78;color:#1b2934;}
            label.draft {color:#eefbff;}
            label.tip {font-size:%dpx;color:#c0d8ee;}
            button.word {color:#96f5db;}
            """%(self.s(33),self.s(7),self.s(14),self.s(18),self.s(26))).encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),css,810)
        self.exit_btn.set_margin_start(self.s(32))
        row=self.restore.get_child()
        self.mode=self.button(row,'单指滚动',self.scroll_mode,210,76)
        GLib.idle_add(self.realign)

    def realign(self):
        self.show(self.bar,6)
        return False

    def button(self,row,name,fn,w,h=88,style=''):
        return super().button(row,name,fn,self.s(w),self.s(h),style)

    def popup(self,border=0):
        win,row=super().popup(self.s(border) if border else 0)
        row.set_spacing(self.s(12))
        return win,row

    def show(self,win,bottom=96,left=None):
        win.show_all()
        win.get_display().sync()
        dims=win.get_preferred_size()[1]
        margin=self.s(bottom)
        xpos=(self.w-dims.width)//2
        if win is self.restore:
            xpos=self.w-dims.width-self.s(16)
        if win is self.keyboard and self.top:
            margin=self.h-dims.height-self.s(12)
        super().show(win,max(0,margin),max(0,xpos))
        # Clip the bounding region too, so there are no opaque square corners.
        left,top,width,height=0,0,dims.width,dims.height
        if win is self.bar:
            left,top,width,height=self.line_rect()
            self.map_hotspot(xpos,self.h-margin-dims.height,dims.width,dims.height)
        radius=min(self.s(23 if win is self.bar else 16),height//2)
        region=web['cairo'].Region()
        for dy in range(radius):
            off=radius-round((radius**2-(radius-.5-dy)**2)**.5)
            for y in (dy,height-1-dy):
                region.union(web['cairo'].RectangleInt(left+off,top+y,width-2*off,1))
        if height>2*radius:
            region.union(web['cairo'].RectangleInt(left,top+radius,width,height-2*radius))
        win.get_window().shape_combine_region(region,0,0)
        self.tiles[win]=(xpos,self.h-margin-dims.height,dims.width,dims.height)

    def control_touch(self, win, kind, slot, now, px, py):
        # A grab on a desktop window may take precedence over its popup children.
        # Route only once, in coordinates relative to the popup.
        self.routes.pop(slot,None)
        super().control_touch(win,kind,slot,now,px,py)

    def touch(self,kind,slot,now,px,py):
        if kind=='down' and self.wheel_timer:
            self.cancel_wheel()
        if kind=='down':
            for win,(a,b,w,h) in reversed(list(self.tiles.items())):
                if win.get_mapped() and a<=px<a+w and b<=py<b+h:
                    self.routes[slot]=(win,a,b)
                    break
        if slot in self.routes:
            win,a,b=self.routes[slot]
            if kind=='up':
                del self.routes[slot]
            super().control_touch(win,kind,slot,now,px-a,py-b)
            return
        if self.menu_win.get_visible() or not self.enabled:
            return super().touch(kind,slot,now,px,py)
        if self.scrolling:
            if kind=='down':
                self.scroll[slot]=py
            elif kind=='up':
                self.scroll.pop(slot,None)
                if not self.scroll:self.flush_wheel()
            elif self.scroll and slot==next(iter(self.scroll)):
                delta=py-self.scroll[slot]
                step=self.s(66)
                lines=int(delta/step)
                if lines:
                    self.scroll[slot]+=step*lines
                    self.send('wheel',lines)
            return
        # Feed the original recognizer panel units, including its tap slop.
        self.pad.touch(kind,slot,now,px/self.scale,py/self.scale)
        if kind=='up' and not self.pad.points:
            self.flush_wheel()

    def cancel_wheel(self):
        if self.wheel_timer:
            GLib.source_remove(self.wheel_timer)
        self.wheel_timer=self.wheel_pending=0

    def flush_wheel(self):
        # While XI2 touch is down Xwayland marks the core pointer as dragging.
        # Chromium can discard those wheel presses. Send only after TouchEnd.
        if not self.wheel_pending or self.wheel_timer:return
        super().send('move',0,0)
        def emit():
            if not self.enabled or not self.io.active():
                self.wheel_pending=0
            if self.wheel_pending:
                direction=1 if self.wheel_pending>0 else -1
                super(Desktop,self).send('wheel',direction)
                self.wheel_pending-=direction
            if self.wheel_pending:return True
            self.wheel_timer=0
            return False
        self.wheel_timer=GLib.timeout_add(32,emit)

    def send(self,action,*args):
        if action=='wheel':
            self.wheel_pending=max(-12,min(12,self.wheel_pending+args[0]))
            return
        if action=='move':
            dx,dy=(v*self.scale for v in args)
            # Slow movements can place the tip on a 3 px scroll thumb.
            speed=max(abs(dx),abs(dy))/self.scale
            gain=.30 if speed<18 else (.60 if speed<32 else 1.)
            if self.held:
                gain=.60
                if abs(dx)*5<abs(dy):
                    dx=0
                if abs(dy)*5<abs(dx):
                    dy=0
            args=(dx*gain,dy*gain)
        super().send(action,*args)
        if action=='move' and self.enabled:
            # The painted arrow tip is inset by 3 px. Align it with the hit
            # point even on a 6 px scroll thumb.
            px,py=map(round,self.pos)
            x.XMoveWindow(self.io.d,self.arrow.get_window().get_xid(),px-3,py-3)
            x.XFlush(self.io.d)

    def scroll_mode(self):
        self.pad.cancel()
        self.scroll.clear()
        self.scrolling=not self.scrolling
        self.handle.queue_draw()
        self.mode.set_label('移动指针' if self.scrolling else '单指滚动')
        cls=self.mode.get_style_context()
        (cls.add_class if self.scrolling else cls.remove_class)('scroll')

    def disable(self):
        self.cancel_wheel()
        if self.scrolling:
            self.scroll_mode()
        self.routes.clear()
        super().disable()

    def back(self):
        if self.keyboard and self.keyboard.get_visible():
            self.fold()
        elif self.enabled:
            self.fold()
            self.disable()
        else:
            self.fold()
            self.io.key('Escape')

    def keys(self):
        was=self.keyboard and self.keyboard.get_visible()
        self.fold()
        if was:
            return
        if not self.keyboard:
            self.make_keyboard()
        self.show(self.keyboard)

    def make_keyboard(self):
        from gi.repository import Pango
        lex=runpy.run_path(str(HOME/'.local/lib/y700-bili-voice/bili_pinyin.py'))['Pinyin']()
        self.keyboard,col=self.popup(15)
        col.set_orientation(Gtk.Orientation.VERTICAL)
        col.set_spacing(self.s(9))
        def row():
            r=Gtk.Box(spacing=self.s(9))
            r.set_halign(Gtk.Align.CENTER)
            col.add(r)
            return r
        def btn(r,title,action,w=137,style=''):
            return self.button(r,title,action,w,80,style)
        preview=row()
        status=Gtk.Label(xalign=0)
        status.set_size_request(self.s(1200),self.s(65))
        status.set_ellipsize(Pango.EllipsizeMode.START)
        status.get_style_context().add_class('draft')
        preview.add(status)
        draft=raw=''
        lang='中'
        page=0
        candidates=[]
        letters=[]
        def refresh():
            nonlocal candidates
            candidates=lex.candidates(raw)
            status.set_text((draft+'   '+raw).strip() or {'中':'拼音输入 · 选词后点「填入」','英':'英文小写','大':'英文大写'}[lang])
            for i,b in enumerate(words):
                j=i+page*6
                b.set_label(candidates[j][0] if j<len(candidates) else '')
                b.set_sensitive(j<len(candidates))
            prev.set_sensitive(page>0)
            nxt.set_sensitive((page+1)*6<len(candidates))
            for b,ch in letters:
                b.set_label(ch.upper() if lang!='英' else ch)
            for b,ch in punctuation:b.set_label(symbol(ch))
            switch.set_label({'中':'中 / 英','英':'英 / 中','大':'英 / 中'}[lang])
            space.set_label('选首词' if candidates else '空格')
            apply.set_sensitive(bool(draft or raw))
        def commit():
            nonlocal draft,raw,page
            if raw:
                draft+=candidates[0][0] if candidates and candidates[0][1]==len(raw) else raw
                raw=''
            page=0
        def put(ch):
            nonlocal draft,raw,page
            if lang=='中' and ch.isalpha():
                if len(raw)<36:
                    raw+=ch
            else:
                commit()
                draft+=ch.upper() if lang=='大' else ch
            page=0
            refresh()
        def choose(i):
            nonlocal draft,raw,page
            if page*6+i>=len(candidates):
                return
            word,n=candidates[page*6+i]
            draft+=word
            raw=raw[n:]
            page=0
            refresh()
        def turn(n):
            nonlocal page
            page+=n
            refresh()
        def clear():
            nonlocal draft,raw,page
            draft=raw=''
            page=0
            refresh()
        def erase():
            nonlocal draft,raw,page
            if raw:raw=raw[:-1]
            elif draft:draft=draft[:-1]
            else:self.io.key('BackSpace')
            page=0
            refresh()
        def toggle(capital=False):
            nonlocal lang
            commit()
            if capital:lang='英' if lang=='大' else '大'
            else:lang='英' if lang=='中' else '中'
            refresh()
        def flip():
            self.top=not self.top
            self.show(self.keyboard)
        def submit():
            commit()
            refresh()
            if draft and self.insert(draft):
                self.fold()
            elif draft:
                status.set_text('剪贴板有非文本内容或正在粘贴 · 草稿已保留')
        btn(preview,'清空',clear,147)
        self.clear_input=clear
        btn(preview,'换边',flip,147)
        btn(preview,'收起',self.fold,147)
        r=row()
        prev=btn(r,'‹',lambda:turn(-1),100)
        words=[btn(r,'',lambda i=i:choose(i),238,'word') for i in range(6)]
        for b in words:b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
        nxt=btn(r,'›',lambda:turn(1),100)
        for line in ('1234567890','qwertyuiop','asdfghjkl','zxcvbnm'):
            r=row()
            for ch in line:
                key=btn(r,ch,lambda ch=ch:put(ch),155)
                if ch.isalpha():letters.append((key,ch))
            if line.startswith('z'):
                btn(r,'退格',erase,243)
        r=row()
        switch=btn(r,'中 / 英',toggle,183)
        btn(r,'大小写',lambda:toggle(True),176)
        def symbol(ch):
            return dict(zip(',.?!','，。？！')).get(ch,ch) if lang=='中' else ch
        punctuation=[]
        for ch in ',.?!/-@':
            punctuation.append((btn(r,ch,lambda ch=ch:put(symbol(ch)),87),ch))
        space=btn(r,'空格',lambda:choose(0) if candidates else put(' '),330)
        apply=btn(r,'填入',submit,220,'submit')
        if isinstance(self,WebPanel):
            btn(r,'回车',lambda:self.io.key('Return'),130)
        refresh()

    def restore_clipboard(self):
        if self.clip:
            cb,text,inserted=self.clip
            self.clip=None
            # Clipboard managers can take ownership immediately. Compare the
            # actual payload, so a newer copy isn't overwritten on cleanup.
            if cb.wait_for_text()==inserted:
                cb.set_text(text or '',-1)
                Gdk.Display.get_default().sync()
                cb.store()
        return False

    def insert(self,text):
        if self.clip or not self.io.active():
            return False
        cb=Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        atom=x.XInternAtom(self.io.d,b'CLIPBOARD',0)
        owner=x.XGetSelectionOwner(self.io.d,atom)
        if owner and (cb.wait_is_image_available() or cb.wait_is_uris_available()):
            return False
        old=cb.wait_for_text() if owner else None
        if (owner and old is None) or not self.io.active():
            return False
        cb.set_text(text,-1)
        Gdk.Display.get_default().sync()
        self.clip=(cb,old,text)
        def paste():
            if not self.clip:return False
            if self.io.active() and cb.wait_for_text()==text:
                self.io.key('Control_L','v')
                self.clear_input()
            GLib.timeout_add(680,self.restore_clipboard)
            return False
        # Give Electron a main-loop turn to notice the new X11 selection.
        GLib.timeout_add(175,paste)
        return True


class WebPanel(Desktop):
    def __init__(self,*args):
        super().__init__(*args)
        self.top=False

    def insert(self,text):
        return web['PanelBase'].insert(self,text)

    def back(self):
        if self.enabled or (self.keyboard and self.keyboard.get_visible()):
            super().back()
        else:
            web['PanelBase'].back(self)


def attach(target):
    app,win,pid,display=target
    if not verified(target) or gest['foreground']()!=target:
        return
    io=web['XInput'](win,win)
    dims=geometry(io)
    if not dims or dims[2]<760 or dims[3]<500:
        return
    def leave():
        if io.active() and verified(target):
            # The WorkBuddy close button only hides the window in the tray.
            # Only the confirmed Exit button uses its native Quit shortcut.
            panel.restore_clipboard()
            if app==4175875793:
                io.key('Control_L','q')
            else:
                gest['close_window'](win,display)
    panel=Desktop(io,*dims[2:],leave)
    endpoint=RUNTIME/f'y700-touch-{pid}-{win}.sock'
    if endpoint.is_socket():endpoint.unlink()
    bus=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
    bus.bind(str(endpoint))
    def message(*_):
        cmd=bus.recv(32)
        if io.active():
            if cmd==b'keyboard':panel.keys()
            if cmd==b'back':
                if panel.menu_win.get_visible():panel.fold()
                else:panel.back()
        return True
    def check():
        if not io.active() or geometry(io)!=dims:
            Gtk.main_quit()
            return False
        return True
    GLib.io_add_watch(bus.fileno(),GLib.PRIORITY_DEFAULT,GLib.IO_IN,message)
    GLib.timeout_add(260,check)
    from gi.repository import GLibUnix
    GLibUnix.signal_add(GLib.PRIORITY_HIGH,signal.SIGTERM,Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        panel.pad.cancel()
        panel.restore_clipboard()
        endpoint.unlink(missing_ok=True)
        bus.close()
        io.passthrough(restore=True)


if __name__=='__main__':
    attach((*map(int,sys.argv[2:5]),':0'))
