"""Relative touch input. Coordinates are logical pixels on the 2560x1600 panel."""
import math


class Pad:
    def __init__(self, send):
        self.send = send
        self.points = {}
        self.state = 'idle'

    def cancel(self):
        if self.state == 'drag':
            self.send('release')
        self.points.clear()
        self.state = 'idle'

    def tick(self, now):
        if self.state == 'pending' and now - self.start >= .50:
            self.state = 'drag'
            self.send('press')

    def touch(self, event, slot, now, x, y):
        if event == 'down':
            if slot in self.points:
                self.cancel()
            n = len(self.points)
            self.points[slot] = (x, y)
            if not n:
                self.state = 'pending'
                self.start = now
                self.anchor = x, y
                self.first = slot
            elif n == 1 and self.state in ('pending', 'move'):
                self.right = self.state == 'pending' and now - self.start < .5
                self.state = 'pair'
                self.second = now
                self.baseline = self.points.copy()
                self.wheel = 0
            else:
                if self.state == 'drag':
                    self.send('release')
                self.state = 'ignore'
            return
        if slot not in self.points:
            return
        if event == 'cancel':
            self.cancel()
            return
        oldx, oldy = self.points[slot]
        self.points[slot] = (x, y)
        if self.state == 'pending' and math.dist(self.anchor, (x, y)) >= 14:
            self.state = 'move'
            oldx, oldy = self.anchor
        if self.state in ('move', 'drag') and (x != oldx or y != oldy):
            # Low gain for targeting fine controls, higher gain for traversing the panel.
            gain = min(2.2, .86 + math.hypot(x-oldx, y-oldy) / 21)
            self.send('move', (x-oldx)*gain, (y-oldy)*gain)
        if self.state == 'pair':
            (ax, ay), (bx, by) = [(u-self.baseline[i][0], v-self.baseline[i][1])
                                  for i, (u, v) in self.points.items()]
            if max(math.hypot(ax, ay), math.hypot(bx, by)) > 20:
                self.right = False
            if ay*by > 0 and abs(ay+by) > abs(ax)+abs(bx):
                distance = (ay+by)/2 - self.wheel
                steps = int(distance / 68)
                if steps:
                    self.wheel += steps*68
                    self.send('wheel', steps)
        if event != 'up':
            return
        if self.state == 'pending' and now-self.start < .5:
            self.send('click', 1)
        elif self.state == 'drag':
            self.send('release')
        elif self.state == 'pair' and self.right and now-self.second <= .32:
            self.send('click', 3)
        del self.points[slot]
        self.state = 'ignore' if self.points else 'idle'
