"""Classify touch traces in landscape pixels, without reading input devices."""
W, H = 2560, 1600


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
