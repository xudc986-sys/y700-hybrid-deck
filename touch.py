"""Window-local touch preview. Requires GTK3 + PyGObject. Never injects actions."""
import time

from optimize.gestures import Swipe, W, H


def main():
    import gi
    gi.require_version("Gtk","3.0")
    from gi.repository import Gdk, Gtk

    window = Gtk.Window(title="Y700 touch preview")
    window.set_default_size(960,600)
    window.connect("destroy",Gtk.main_quit)
    area = Gtk.DrawingArea()
    area.add_events(Gdk.EventMask.TOUCH_MASK)
    window.add(area)
    state = Swipe()
    points = {}
    message = "F11 fullscreen    Esc close"

    def draw(widget,ctx):
        ctx.scale(widget.get_allocated_width()/W,widget.get_allocated_height()/H)
        ctx.set_source_rgb(.05,.08,.13)
        ctx.paint()
        for x,y in [(60,60),(2500,60),(60,1540),(2500,1540),(1280,800)]:
            ctx.set_source_rgb(.4,.62,.9)
            ctx.arc(x,y,42,0,6.284)
            ctx.stroke()
        ctx.set_source_rgb(.3,1,.7)
        for x,y in points.values():
            ctx.arc(x,y,40,0,6.284)
            ctx.fill()
        ctx.set_font_size(55)
        ctx.move_to(180,240)
        ctx.show_text(message)

    def touch(widget,event):
        nonlocal message
        kind = {Gdk.EventType.TOUCH_BEGIN:"down",Gdk.EventType.TOUCH_UPDATE:"move",
                Gdk.EventType.TOUCH_CANCEL:"cancel",Gdk.EventType.TOUCH_END:"up"}[event.type]
        slot = event.get_event_sequence()
        x = W*event.x/widget.get_allocated_width()
        y = H*event.y/widget.get_allocated_height()
        if kind in ("down","move"):
            if not points:
                message = "..."
            points[slot] = (x,y)
        else:
            points.pop(slot,None)
        result = state.event(kind,slot,time.monotonic(),x,y)
        if not points:
            message = result or "-"
        widget.queue_draw()
        return True

    def key(widget,event):
        if event.keyval == Gdk.KEY_Escape:
            widget.destroy()
        elif event.keyval == Gdk.KEY_F11:
            widget.fullscreen()

    window.connect("key-press-event",key)
    area.connect("draw",draw)
    area.connect("touch-event",touch)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
