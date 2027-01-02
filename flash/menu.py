"""Offline TB321FU touch replay. No device access, slot changes or reboot."""

def zone(x,y):
    # Measured udev calibration 0 1 0 -1 0 1. Raw coordinates are in tenths.
    u,v=y/10,(15999-x)/10
    if 512<=v<1376:
        if 128<=u<1228.8:return 'armada'
        if 1331.2<=u<2432:return 'hyperos'

class Tap:
    def __init__(self):
        self.slot=0
        self.down=set()
        self.pt=[None,None]
        self.reset()

    def reset(self):
        self.start=self.origin=None
        self.pt=[None,None]
        self.bad=False
        self.lift=False

    def feed(self,t,kind,code,value):
        if kind==0 and code==3:
            raise IOError('lost touch events')
        if kind==3:
            if code==47:self.slot=value
            elif code==57:
                if value>=0:
                    if self.down or self.slot!=0 or self.lift:self.bad=True
                    self.down.add(self.slot)
                    if self.slot==0:self.start=t
                else:
                    self.down.discard(self.slot)
                    if self.slot==0:self.lift=True
            elif not self.slot and code in (53,54):self.pt[code-53]=value
        if kind==0 and code==0:
            if self.start is not None and None not in self.pt:
                if self.origin is None:self.origin=tuple(self.pt)
                if sum((a-b)**2 for a,b in zip(self.origin,self.pt))>768**2:self.bad=True
            if not self.down:
                result=None
                if self.lift and not self.bad and self.origin and 0<t-self.start<1.4:
                    if zone(*self.origin)==zone(*self.pt):result=zone(*self.pt)
                self.reset()
                return result

def decide(choice, verified=False, switch_ok=False, reboot_ok=False):
    """Model outcomes from synthetic inputs. Never perform any of the actions."""
    if choice is None or choice == "armada":
        return "armada"
    if choice != "hyperos":
        raise ValueError("unknown card")
    if not verified:
        return "blocked"
    if not switch_ok:
        return "switch-failed"
    if not reboot_ok:
        return "request-return-a"
    return "reboot-requested"


if __name__ == "__main__":
    for x, y in [(8200, 6400), (7900, 18500), (8500, 12800)]:
        choice = zone(x, y)
        print(x, y, choice, decide(choice))
