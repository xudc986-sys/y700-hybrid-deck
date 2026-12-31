"""Replay libinput touch sequences without sending input to a device."""
import unittest
from unittest.mock import patch
from y700_gestures import Swipe, bili_action, perform


def drag(*points, duration=.24, delay=.03, cancel=False):
    swipe = Swipe()
    for i,(x,y,_,_) in enumerate(points):
        swipe.event('down',i,1+i*delay,x,y)
    for i,(_,_,x,y) in enumerate(points):
        swipe.event('move',i,1+duration*.9,x,y)
    if cancel:
        swipe.cancel()
    return [a for i in reversed(range(len(points)))
            if (a:=swipe.event('up',i,1+duration))]


class Gestures(unittest.TestCase):
    def test_bili_routes(self):
        game=(2597746976,0x80000001,14859,':0')
        self.assertFalse(bili_action('shot',game))
        self.assertFalse(bili_action('keyboard',(game[0],12,game[2],':0')))
        with patch('y700_gestures.foreground',return_value=game), \
                patch('y700_gestures.bili_action',return_value=True) as routed, \
                patch('y700_gestures.sp.run') as spawn, \
                patch('y700_gestures.close_android') as close:
            for action in ('keyboard','exit'):
                perform(action,game)
                routed.assert_called_with(action,game)
            spawn.assert_not_called()
            close.assert_not_called()

    def test_actions(self):
        self.assertEqual(drag((15,500,310,520)),[])
        self.assertEqual(drag((2545,810,2320,808)),[])
        self.assertEqual(drag((1210,1585,1200,1100)),['exit'])
        self.assertEqual(drag((900,810,920,1160),(1180,810,1170,1120)),['shot'])
        self.assertEqual(drag((900,1585,910,1190),(1140,1580,1150,1180)),[])
        taps=[(840,610,843,613),(1000,605,1020,622),(1250,633,1243,628)]
        self.assertEqual(drag(*taps),['keyboard'])
        self.assertEqual(drag(*taps,duration=.6),[])
        self.assertEqual(drag(*taps,taps[0]),[])
        self.assertEqual(drag(*taps[:2]),[])

    def test_ignore(self):
        bottom = (1280,1580,1280,1080)
        for points in ([(300,550,650,550)],[(820,1450,820,850)],
                       [(2,500,116,501)],[(12,250,452,712)],
                       [(820,1580,820,1350)], [bottom,(890,1585,890,1585)],
                       [bottom,(890,600,890,950)], [bottom,bottom,bottom],
                       [(980,620,1130,930),(1430,630,1270,940)]):
            self.assertEqual(drag(*points),[],points)
        self.assertEqual(drag(bottom,duration=1),[])
        self.assertEqual(drag(bottom,cancel=True),[])
        self.assertEqual(drag(bottom,bottom,delay=.21),[])

    def test_lift_retouch_and_lost_contact(self):
        swipe=Swipe()
        for kind,slot,t in [('down',0,1),('down',1,1.01),('up',0,1.1),
                            ('down',0,1.12),('up',0,1.22),('up',1,1.23),
                            ('down',0,2),('cancel',0,2.02),('up',0,2.3)]:
            if kind=='down':
                swipe.event(kind,slot,t,700,1580)
                swipe.event('move',slot,t+.01,700,1100)
            else:
                self.assertIsNone(swipe.event(kind,slot,t))


if __name__=='__main__':
    unittest.main()
