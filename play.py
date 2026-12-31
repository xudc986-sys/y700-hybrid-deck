"""Armada user-session helpers. No root, telemetry, resident agents or global changes."""
import argparse
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import threading
import time


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def status():
    return sp.check_output(["waydroid","status"],text=True,timeout=6,stderr=sp.DEVNULL)


def session(text, state, display=None):
    def value(k):
        return re.findall(r"(?m)^"+k+r":[ \t]*(\S+)",text)
    return value("Session")==[state] and (display is None or value("Wayland display")==[display])


def doctor():
    print("Architecture",os.uname().machine)
    for name in "flatpak waydroid sway swaymsg gamescope steam".split():
        print(name, "on PATH" if shutil.which(name) else "check packaging")
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    print("gamescope-0 socket", (runtime/"gamescope-0").is_socket())
    print("session bus", (runtime/"bus").is_socket())
    print("home free GiB", shutil.disk_usage(Path.home()).free//2**30)


def sample():
    info = Path("/proc/meminfo").read_text()
    def amount(key):
        return int(re.search(r"(?m)^"+key+r":\s+(\d+) kB",info)[1])
    available = amount("MemAvailable")
    pressure = Path("/proc/pressure/memory")
    psi = "unknown"
    if pressure.exists():
        psi = re.search(r"some avg10=([0-9.]+)",pressure.read_text())[1]
    print("available MiB", available//1024, "used %",round(100-100*available/amount("MemTotal"),1),
          "PSI some avg10",psi,flush=True)


def android(pkg):
    require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+",pkg),"package")
    rt = Path(os.environ["XDG_RUNTIME_DIR"])
    uid = os.getuid() if hasattr(os, "getuid") else rt.stat().st_uid
    require(rt.is_absolute() and rt.stat().st_uid == uid and
            re.fullmatch(r"/[a-zA-Z0-9_./-]+",str(rt)), "user session")
    require((rt/"gamescope-0").is_socket() and (rt/"bus").is_socket(), "need game mode Wayland and D-Bus")
    require(all(shutil.which(x) for x in ("sway","waydroid")), "missing tools")
    import fcntl
    sp.run(["systemctl","is-active","--quiet","waydroid-container.service"],check=True,timeout=6)
    lock = (rt/"deck-waydroid.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    require(session(status(),"STOPPED"),"save and close existing session first")
    stop = threading.Event()
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,lambda *_:stop.set())
    with tempfile.TemporaryDirectory(dir=rt) as folder:
        cfg,info = (Path(folder)/n for n in ("sway.conf","socket"))
        cfg.write_text("swaybg_command -\nxwayland disable\ndefault_border none\n"
                       "output * mode --custom 2560x1600\nfocus_follows_mouse no\n"
                       "exec printenv WAYLAND_DISPLAY SWAYSOCK > "+str(info)+"\n")
        env = dict(os.environ,WAYLAND_DISPLAY="gamescope-0",WLR_BACKENDS="wayland",
                   WLR_RENDERER="gles2",WLR_NO_HARDWARE_CURSORS="1")
        for key in ("DISPLAY","SWAYSOCK"):
            env.pop(key,None)
        sway = sp.Popen(["sway","-c",str(cfg)],env=env,start_new_session=True)
        display = child = None
        try:
            for _ in range(100):
                if stop.wait(.1) or sway.poll() is not None:
                    raise ValueError("compositor stopped")
                if info.is_file() and len(info.read_text().splitlines()) == 2:
                    break
            display,sock = info.read_text().splitlines()
            require(re.fullmatch("wayland-[0-9]+",display) and (rt/display).is_socket()
                    and Path(sock).is_socket(), "nested socket")
            require(session(status(),"STOPPED"),"session changed")
            child = sp.Popen(["waydroid","session","start"],env=dict(os.environ,WAYLAND_DISPLAY=display))
            for _ in range(45):
                if stop.wait(1) or sway.poll() is not None:
                    return
                if session(status(),"RUNNING",display):
                    out = sp.check_output(["waydroid","app","list"],text=True,timeout=10)
                    if re.search(r"(?m)^\s*packageName:\s*"+re.escape(pkg)+r"\s*$",out):
                        break
            else:
                raise ValueError("package unavailable or wrong display")
            sp.run(["waydroid","app","launch",pkg],timeout=20,check=True,
                   env=dict(os.environ,WAYLAND_DISPLAY=display))
            while not stop.wait(2) and sway.poll() is None and session(status(),"RUNNING",display):
                pass
        finally:
            try:
                if display and child and session(status(),"RUNNING",display):
                    sp.run(["waydroid","session","stop"],timeout=12,check=True)
            finally:
                for proc in (child,sway):
                    if proc and proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=5)
                        except sp.TimeoutExpired:
                            proc.kill()
                            proc.wait()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("doctor","memory","android"))
    cli.add_argument("package",nargs="?",default="")
    args = cli.parse_args()
    for key in ("LD_PRELOAD","LD_LIBRARY_PATH","STEAM_COMPAT_DATA_PATH","STEAM_COMPAT_CLIENT_INSTALL_PATH"):
        os.environ.pop(key,None)
    try:
        require(not hasattr(os, "getuid") or os.getuid() != 0, "run as desktop user")
        require(os.name == "posix", "run on the Armada Linux device")
        if args.action == "doctor":
            doctor()
        elif args.action == "memory":
            for i in range(13):
                sample()
                if i<12:
                    time.sleep(5)
        else:
            android(args.package)
    except (OSError,KeyError,sp.SubprocessError,ValueError) as err:
        print("STOP", args.action, str(err) if type(err)==ValueError else type(err).__name__)
        sys.exit(2)
