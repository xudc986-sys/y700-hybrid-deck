import os
from pathlib import Path
import runpy
import socket
import tempfile
import unittest
from unittest.mock import patch

import y700_gestures as gest
from y700_pad import Pad


class TouchTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.pad = Pad(lambda *args: self.sent.append(args))

    def event(self, kind, i=0, t=.1, x=500, y=500):
        self.pad.touch(kind, i, t, x, y)

    def test_tap_and_move_are_mutually_exclusive(self):
        self.event('down')
        self.event('up', t=.24, x=502)
        self.event('down', t=.4)
        self.event('move', t=.5, x=530)
        self.event('up', t=.6, x=530)
        self.assertEqual([a[0] for a in self.sent], ['click', 'move'])
        self.assertEqual(self.sent[0], ('click', 1))

    def test_long_hold_and_focus_loss(self):
        self.event('down')
        self.pad.tick(.62)
        self.event('move', t=.71, y=520)
        self.pad.cancel()
        self.pad.cancel()
        self.event('up', t=.8)
        self.assertEqual([a[0] for a in self.sent], ['press', 'move', 'release'])

    def test_right_click_and_three_fingers(self):
        for n in (2, 3):
            self.sent.clear()
            for i in range(n):
                self.event('down', i, .1+i*.03, x=500+100*i)
            for i in reversed(range(n)):
                self.event('up', i, .25, x=500+100*i)
            self.assertEqual(self.sent, [('click', 3)] if n == 2 else [])

    def test_scroll_and_pinch(self):
        for dy in (-340, 340):
            self.sent.clear()
            self.event('down')
            self.event('down', 1)
            self.event('move', 0, .13, y=840)
            self.event('move', 1, .14, y=500+dy)
            self.event('up', 1, .18, y=500+dy)
            self.event('up', 0, .2, y=840)
            self.assertEqual(self.sent, [('wheel', 5)] if dy > 0 else [])

    def test_one_release_when_second_finger_interrupts_drag(self):
        self.event('down')
        self.pad.tick(.64)
        self.event('down', 1, .7)
        self.event('up', 1, .75)
        self.event('up', 0, .80)
        self.assertEqual(self.sent, [('press',), ('release',)])

    def test_scope_and_legacy(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, XDG_RUNTIME_DIR=d):
            if not hasattr(socket,'SO_PASSCRED') or not hasattr(os,'getuid'):
                self.skipTest('Linux sockets only')
            for target,name in [((99,123,456,':0'),'y700-touch-456-123.sock'),
                                ((gest.HUB_ID,0x80000001,os.getpid(),':0'),bytes(1)+f'y700-frame-{os.getuid()}-{os.getpid()}'.encode())]:
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                    s.settimeout(.4)
                    s.bind(name if isinstance(name,bytes) else str(Path(d)/name))
                    for action, expected in [('exit',b'back'),('outer-edge',b'skip'),('two-finger',b'skip')]:
                        self.assertTrue(gest.touch_action(action,target))
                        self.assertEqual(s.recv(20),expected)
                    self.assertFalse(gest.touch_action('shot',target))
                    self.assertFalse(gest.touch_action('exit',(99,123,457,':0')))
            self.assertFalse(gest.touch_action('keyboard',(gest.HUB_ID,0x80000001,72,':0')))

    def test_legacy_screenshot_and_close(self):
        target = (123, 15, 145, ':0')
        with patch.object(gest,'foreground',return_value=target), \
             patch.object(gest,'touch_action',return_value=False), \
             patch.object(gest,'query',return_value='_NET_WM_PID(CARDINAL) = 145\nWM_DELETE_WINDOW'), \
             patch.object(gest,'close_window') as close, patch.object(gest,'ctl') as ctl, \
             patch.object(gest,'PICTURES',Path(tempfile.gettempdir())):
            gest.perform('outer-edge',target)
            close.assert_called_once_with(15,':0')
            gest.perform('two-finger',target)
            self.assertEqual(ctl.call_args[0][0],'screenshot')

    def test_center_only(self):
        swipe = gest.Swipe()
        for x, expected in [(1280,'exit'),(1550,'outer-edge')]:
            swipe.paths = {1:(x,1590,x,1100)}
            self.assertEqual(gest.gesture_name('exit',swipe),expected)


if __name__ == '__main__':
    unittest.main()
