"""Run the existing wiliwili Flatpak with a private voice-search layer in Game Mode."""
import os
import json
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import tempfile
import time

HOME=Path.home()
BASE=Path(__file__).resolve().parent
LIB=HOME/'.local/lib/y700-frame/usr'
RUNTIME=Path(os.environ['XDG_RUNTIME_DIR'])
APP=['flatpak','run','--user','--nofilesystem=home','--nofilesystem=~/.steam',
     '--socket=x11','--nosocket=wayland','cn.xfangfang.wiliwili']


def _default_search_state():
    return BASE/'previous-search.json'


def prepare_search(path, state_dir=None, running=None):
    # On first launch, use the native text dialog in place of the TV letter grid.
    # No account information is copied into the rollback record.
    state=Path(state_dir)/'previous-search.json' if state_dir else _default_search_state()
    if state.exists() or path.is_symlink() or not path.is_file():
        return
    if running is None:
        running=sp.run(['pgrep','-u',str(os.getuid()),'-x','wiliwili'],stdout=sp.DEVNULL).returncode!=1
    if running:
        return
    original=path.read_bytes()
    data=json.loads(original)
    opts=data.setdefault('setting',{})
    if opts.get('search_tv_mode') is False:
        # Already using the native text dialog: nothing to change or record.
        return
    before={k:opts[k] for k in ('search_tv_mode',) if k in opts}
    opts['search_tv_mode']=False
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(json.dumps(data,ensure_ascii=False,indent=2).encode())
    try:
        if original!=path.read_bytes():
            return
        with state.open('x') as out:
            json.dump(before,out)
        try:
            os.replace(tmp.name,path)
        except OSError:
            state.unlink()
            raise
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def stop(child):
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=3)
        except sp.TimeoutExpired:
            child.kill()
            child.wait()


def main():
    if not (RUNTIME/'gamescope-0').is_socket() or not (LIB/'bin/sway').is_file():
        os.execvp(APP[0],APP)
    done=False
    def shutdown(*_):
        nonlocal done
        done=True
    for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
        signal.signal(sig,shutdown)
    env=dict(os.environ,WAYLAND_DISPLAY='gamescope-0',WLR_BACKENDS='wayland',
             WLR_RENDERER='gles2',WLR_NO_HARDWARE_CURSORS='1',
             LD_LIBRARY_PATH=str(LIB/'lib64'),GI_TYPELIB_PATH=str(LIB/'lib64/girepository-1.0'))
    for k in ('DISPLAY','SWAYSOCK','GDK_BACKEND'):
        env.pop(k,None)
    with tempfile.TemporaryDirectory(dir=RUNTIME,prefix='bili-voice-') as tmp:
        cfg=Path(tmp)/'config'
        info=Path(tmp)/'info'
        cfg.write_text('swaybg_command -\nxwayland force\ndefault_border none\n'
                       'focus_follows_mouse no\noutput * mode --custom 2560x1600\n'
                       'exec printenv DISPLAY WAYLAND_DISPLAY SWAYSOCK > '+str(info)+'\n')
        app=panel=comp=None
        sock=None
        try:
            comp=sp.Popen([LIB/'bin/sway','-c',cfg],env=env)
            for _ in range(100):
                if done:
                    return
                if comp.poll() is not None:
                    break
                lines=info.read_text().splitlines() if info.is_file() else []
                if len(lines)==3 and re.fullmatch(r':[0-9]+',lines[0]) and lines[0] not in (':0',':1'):
                    display,wayland,sock=lines
                    if not Path(sock).is_socket() or not (RUNTIME/wayland).is_socket():
                        sock=None
                        break
                    def spawn_panel():
                        return sp.Popen([sys.executable,'-I','-B',BASE/'bili_voice.py',str(comp.pid)],
                               env=dict(env,DISPLAY=display,WAYLAND_DISPLAY=wayland,SWAYSOCK=sock,
                                        GDK_BACKEND='wayland,x11'))
                    try:
                        prepare_search(HOME/'.var/app/cn.xfangfang.wiliwili/config/wiliwili/wiliwili_config.json')
                    except (OSError,ValueError,TypeError,KeyError):
                        print('Unable to configure wiliwili search mode',file=sys.stderr)
                    panel=spawn_panel()
                    retries=2
                    app=sp.Popen(APP,env=dict(os.environ,DISPLAY=display))
                    break
                time.sleep(.08)
            while app and app.poll() is None and not done and comp.poll() is None:
                if panel.poll() is not None and retries:
                    retries-=1
                    panel=spawn_panel()
                time.sleep(.25)
        finally:
            stop(app)
            stop(panel)
            if sock and comp.poll() is None:
                time.sleep(.6)
                try:
                    sp.run([LIB/'bin/swaymsg','-s',sock,'-q','exit'],env=env,timeout=2)
                    comp.wait(timeout=3)
                except (OSError,sp.TimeoutExpired):
                    pass
            stop(comp)
    if app is None and not done:
        os.execvp(APP[0],APP)


if __name__=='__main__':
    main()
