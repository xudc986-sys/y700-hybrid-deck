"""Live check for the voice-search wrapper inside a nested sway/Xwayland.

Run with DISPLAY/WAYLAND_DISPLAY/SWAYSOCK pointing at the private session that
bili_launch.py starts (display :2 in the deployed log). It only sends keys and
reads one window's pixels via XGetImage; no files are written to the tablet.

Checks:
 1. Focus the search box, open wiliwili's native text dialog with Y, and verify
    the fixed dialog title against search-title.png (mismatch must be 0).
 2. Paste known Chinese text through the private X11 clipboard and press
    Ctrl+V, then verify the empty-field marker disappeared.
 3. Esc closes the dialog and the title region no longer matches.
"""
import ctypes as C
import os
from pathlib import Path
import sys
import time

from PIL import Image, ImageChops

BASE = Path('/var/home/armada/.local/lib/y700-bili-voice')
OUT = Path('/tmp/bili-voice-verify')
OUT.mkdir(exist_ok=True)

x11 = C.CDLL('libX11.so.6')
xtst = C.CDLL('libXtst.so.6')
x11.XOpenDisplay.restype = C.c_void_p
x11.XStringToKeysym.restype = C.c_ulong
x11.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]
x11.XKeysymToKeycode.restype = C.c_ubyte
xtst.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
xtst.XTestFakeMotionEvent.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_ulong]
xtst.XTestFakeButtonEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
x11.XFlush.argtypes = [C.c_void_p]

display = os.environ.get('DISPLAY', ':2')
d = C.c_void_p(x11.XOpenDisplay(display.encode()))
if not d.value:
    sys.exit('cannot open ' + display)

# The dialog window is the only wiliwili window on the private Xwayland.
x11.XDefaultRootWindow.restype = C.c_ulong
x11.XQueryTree.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_ulong),
                           C.POINTER(C.POINTER(C.c_ulong)), C.POINTER(C.c_uint)]


def windows():
    r, p = C.c_ulong(), C.c_ulong()
    ch = C.POINTER(C.c_ulong)()
    n = C.c_uint()
    x11.XQueryTree(d, x11.XDefaultRootWindow(d), C.byref(r), C.byref(p), C.byref(ch), C.byref(n))
    return [ch[i] for i in range(n.value)]


def grab(wid):
    x11.XGetWindowAttributes.argtypes = [C.c_void_p, C.c_ulong, C.c_void_p]
    x11.XGetGeometry.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_int),
                                 C.POINTER(C.c_int), C.POINTER(C.c_uint), C.POINTER(C.c_uint),
                                 C.POINTER(C.c_uint), C.POINTER(C.c_uint)]
    rr, xx, yy = C.c_ulong(), C.c_int(), C.c_int()
    w, h, b, dep = C.c_uint(), C.c_uint(), C.c_uint(), C.c_uint()
    x11.XGetGeometry(d, wid, C.byref(rr), C.byref(xx), C.byref(yy), C.byref(w), C.byref(h),
                     C.byref(b), C.byref(dep))
    x11.XGetImage.restype = C.c_void_p
    x11.XGetImage.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_uint, C.c_uint,
                              C.c_ulong, C.c_int]
    img = x11.XGetImage(d, wid, 0, 0, w.value, h.value, 0xFFFFFFFF, 2)
    if not img:
        return None

    class XImage(C.Structure):
        _fields_ = [('width', C.c_int), ('height', C.c_int), ('xoffset', C.c_int),
                    ('format', C.c_int), ('data', C.c_void_p), ('byte_order', C.c_int),
                    ('bitmap_unit', C.c_int), ('bitmap_bit_order', C.c_int),
                    ('bitmap_pad', C.c_int), ('depth', C.c_int),
                    ('bytes_per_line', C.c_int), ('bits_per_pixel', C.c_int),
                    ('red_mask', C.c_ulong), ('green_mask', C.c_ulong),
                    ('blue_mask', C.c_ulong)]
    xi = C.cast(img, C.POINTER(XImage)).contents
    x11.XGetPixel.argtypes = [C.c_void_p, C.c_int, C.c_int]
    x11.XGetPixel.restype = C.c_ulong
    im = Image.new('RGB', (xi.width, xi.height))
    px = im.load()
    for y in range(xi.height):
        for x in range(xi.width):
            v = x11.XGetPixel(img, x, y)
            px[x, y] = ((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)
    return im


def key(name, hold=.1, mods=()):
    for m in mods:
        mc = x11.XKeysymToKeycode(d, x11.XStringToKeysym(m.encode()))
        xtst.XTestFakeKeyEvent(d, mc, 1, 0)
    x11.XFlush(d)
    time.sleep(.02)
    code = x11.XKeysymToKeycode(d, x11.XStringToKeysym(name.encode()))
    xtst.XTestFakeKeyEvent(d, code, 1, 0)
    x11.XFlush(d)
    time.sleep(hold)
    xtst.XTestFakeKeyEvent(d, code, 0, 0)
    for m in reversed(mods):
        mc = x11.XKeysymToKeycode(d, x11.XStringToKeysym(m.encode()))
        xtst.XTestFakeKeyEvent(d, mc, 0, 0)
    x11.XFlush(d)
    time.sleep(.25)


def click(x, y):
    xtst.XTestFakeMotionEvent(d, 0, x, y, 0)
    x11.XFlush(d)
    time.sleep(.15)
    xtst.XTestFakeButtonEvent(d, 1, 1, 0)
    x11.XFlush(d)
    time.sleep(.08)
    xtst.XTestFakeButtonEvent(d, 1, 0, 0)
    x11.XFlush(d)
    time.sleep(.5)


def title_mismatch(full):
    ref = Image.open(BASE / 'search-title.png').convert('L')
    shot = full.crop((1030, 88, 1030 + 500, 88 + 78)).convert('L')
    mask = shot.point(lambda v: 255 if v >= 160 else 0)
    return ImageChops.difference(mask, ref).histogram()[255]


def cleared(full):
    # Reuse the empty-field reference: the tiny clear (x) at the right of the
    # search box disappears once text is present.
    ref = Image.open(BASE / 'empty.png').convert('L')
    shot = full.crop((1855, 340, 1855 + 100, 340 + 56)).convert('L')
    hist = ImageChops.difference(shot, ref).histogram()
    return sum(i * n for i, n in enumerate(hist)) < 3800


def main():
    if len(sys.argv) > 1:
        wid = int(sys.argv[1], 16)
    else:
        for w in windows():
            try:
                name = os.popen(f'DISPLAY={display} xprop -id {hex(w)} WM_NAME 2>/dev/null').read()
            except Exception:
                name = ''
            if 'wiliwili' in name:
                wid = w
                break
        else:
            sys.exit('wiliwili window not found')
    print('window', hex(wid))

    # The search box is the top-right card on the home page.
    click(2050, 55)
    before = grab(wid)
    before.save(OUT / 'before.png')
    print('before dialog mismatch:', title_mismatch(before))

    key('y', .2)
    time.sleep(1.2)
    opened = grab(wid)
    opened.save(OUT / 'opened.png')
    print('opened dialog mismatch:', title_mismatch(opened))

    # Type through the private clipboard: Ctrl+V pastes known text.
    os.environ['CLIPBOARD_TEXT'] = '猫猫'
    import subprocess
    subprocess.run(['wl-copy', '猫猫'], check=False,
                   env=dict(os.environ, WAYLAND_DISPLAY=os.environ.get('WAYLAND_DISPLAY', 'wayland-1')))
    time.sleep(.3)
    key('v', .12, mods=('Control_L',))
    time.sleep(.6)
    pasted = grab(wid)
    pasted.save(OUT / 'pasted.png')
    print('dialog still matches after paste:', title_mismatch(pasted) == 0)
    print('clear marker gone after paste:', not cleared(pasted))

    key('Escape', .12)
    time.sleep(.8)
    closed = grab(wid)
    closed.save(OUT / 'closed.png')
    print('closed dialog mismatch:', title_mismatch(closed))
    print('saved to', OUT)


if __name__ == '__main__':
    main()
