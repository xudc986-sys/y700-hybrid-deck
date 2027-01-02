import unittest
from flash.menu import Tap, decide


class MenuReplay(unittest.TestCase):
    def test_touch_matrix(self):
        for x,y,want in [(8200,6400,'armada'),(7900,18500,'hyperos'),(8500,12800,None),(0,6400,None)]:
            for mode in ('tap','long','drag','multi'):
                a=Tap()
                for code,v in [(47,0),(57,9),(53,x),(54,y)]:a.feed(0,3,code,v)
                a.feed(0,0,0,0)
                if mode=='multi':
                    for code,v in [(47,1),(57,2),(57,-1),(47,0)]:a.feed(.1,3,code,v)
                if mode=='drag':a.feed(.1,3,54,y+1500)
                a.feed(.2,3,57,-1)
                self.assertEqual(a.feed(2 if mode=='long' else .2,0,0,0), want if mode=='tap' else None)

    def test_missing_axis_and_lost_events(self):
        tap = Tap()
        for y, expected in [(18500, 'hyperos'), (None, None)]:
            tap.feed(0, 3, 57, 9)
            tap.feed(0, 3, 53, 8000)
            if y is not None:
                tap.feed(0, 3, 54, y)
            tap.feed(.1, 0, 0, 0)
            tap.feed(.2, 3, 57, -1)
            self.assertEqual(tap.feed(.2, 0, 0, 0), expected)
        with self.assertRaises(IOError):
            tap.feed(.3, 0, 3, 0)

    def test_outcomes(self):
        self.assertEqual(decide(None), 'armada')
        self.assertEqual(decide('armada', True), 'armada')
        self.assertEqual(decide('hyperos'), 'blocked')
        self.assertEqual(decide('hyperos', True), 'switch-failed')
        self.assertEqual(decide('hyperos', True, True), 'request-return-a')
        self.assertEqual(decide('hyperos', True, True, True), 'reboot-requested')
