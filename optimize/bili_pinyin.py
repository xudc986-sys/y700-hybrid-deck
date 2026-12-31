"""Offline Bilibili touch keyboard. The read-only lexicon uses Rime Ice data."""
import math
import sqlite3
from functools import lru_cache
from pathlib import Path

LEXICON=Path(__file__).resolve().parent/'dict/pinyin.sqlite'


class Pinyin:
    def __init__(self, path=LEXICON):
        self.db=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)

    @lru_cache(maxsize=512)
    def words(self, code):
        return self.db.execute("select word,-cost from lex where code=? order by cost limit 400",
                               (code,)).fetchall()

    def candidates(self, code):
        if not code:
            return []
        # Prefer whole words, then a sequence of common words and shorter prefixes.
        n=len(code)
        best={n:(0,'')}
        for start in range(n-1,-1,-1):
            for end in range(start+1,min(n,start+32)+1):
                if end not in best:
                    continue
                words=self.words(code[start:end])
                if not words:
                    continue
                word,freq=words[0]
                score=best[end][0]+math.log(1+min(freq,800000))-18
                if start not in best or score>best[start][0]:
                    best[start]=(score,word+best[end][1])
        out={word:n for word,_ in self.words(code)[:3]}
        if 0 in best:
            out[best[0][1]]=n
        for end in range(n,0,-1):
            for word,_ in self.words(code[:end]):
                out.setdefault(word,end)
        return list(out.items())


def keyboard(Gtk, parent, submit, close):
    from gi.repository import Pango
    lex=Pinyin()
    area=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
    area.get_style_context().add_class('keys')
    area.set_halign(Gtk.Align.CENTER)
    parent.add(area)
    raw=draft=''
    mode='中'
    page=0
    words=[]
    def row():
        r=Gtk.Box(spacing=12)
        r.set_halign(Gtk.Align.CENTER)
        area.add(r)
        return r
    def button(r,name,width,fn,style='key'):
        b=Gtk.Button(label=name)
        b.get_style_context().add_class(style)
        b.set_size_request(width,90)
        b.set_can_focus(False)
        b.connect('clicked',lambda *_:fn())
        r.add(b)
        return b
    preview=row()
    label=Gtk.Label(xalign=0)
    label.set_ellipsize(Pango.EllipsizeMode.START)
    label.set_size_request(1410,72)
    label.get_style_context().add_class('preview')
    preview.add(label)
    button(preview,'清空',180,lambda:clear())
    choices=row()
    slots=[]
    prev=button(choices,'‹',95,lambda:turn(-1))
    for i in range(6):
        b=button(choices,'',218,lambda i=i:pick(i),'candidate')
        b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
        slots.append(b)
    nxt=button(choices,'›',95,lambda:turn(1))
    def render():
        nonlocal words
        words=lex.candidates(raw)
        label.set_text((draft+'   '+raw).strip() or '输入全拼或英文，选好词后点「填入」')
        for i,b in enumerate(slots):
            pos=page*6+i
            b.set_label(words[pos][0] if pos<len(words) else '')
            b.set_sensitive(pos<len(words))
        prev.set_sensitive(page>0)
        nxt.set_sensitive(len(words)>page*6+6)
        accept.set_sensitive(bool(draft or raw))
        space.set_label('选首词' if words else '空格')
        toggle.set_label('中 / 英' if mode=='中' else '英 / 中')
        for b,ch in letters:
            b.set_label(ch.upper() if mode=='中' else ch)
    def clear():
        nonlocal draft,raw,page,mode
        draft=raw=''
        page=0
        mode='中'
        render()
    def turn(delta):
        nonlocal page
        page+=delta
        render()
    def pick(i):
        nonlocal page,draft,raw
        if page*6+i>=len(words):
            return
        word,size=words[page*6+i]
        draft=(draft+word)[:32]
        raw=raw[size:]
        page=0
        render()
    def commit():
        nonlocal draft,raw,page
        if raw:
            draft=(draft+(words[0][0] if words and words[0][1]==len(raw) else raw))[:32]
            raw=''
            page=0
        render()
    def put(ch):
        nonlocal raw,draft,page
        if mode=='中' and ch.isalpha():
            if len(raw)<40 and len(draft)<32:
                raw+=ch
        else:
            commit()
            draft=(draft+ch)[:32]
        page=0
        render()
    def back():
        nonlocal draft,raw,page
        if raw:
            raw=raw[:-1]
        else:
            draft=draft[:-1]
        page=0
        render()
    def switch():
        nonlocal mode,draft,raw
        draft=(draft+raw)[:32]
        raw=''
        mode='英' if mode=='中' else '中'
        render()
    def apply():
        commit()
        if draft.strip():
            submit(draft.strip())
    letters=[]
    for keys in ('1234567890','qwertyuiop','asdfghjkl','zxcvbnm'):
        r=row()
        for ch in keys:
            b=button(r,ch,149,lambda ch=ch:put(ch))
            if ch.isalpha():
                letters.append((b,ch))
        if keys[0]=='z':
            button(r,'退格',228,back,'aux')
    last=row()
    toggle=button(last,'中 / 英',232,switch,'aux')
    button(last,'-',150,lambda:put('-'))
    space=button(last,'空格',468,lambda:pick(0) if words else put(' '))
    button(last,'.',150,lambda:put('.'))
    button(last,'收起',210,close,'aux')
    accept=button(last,'填入',322,apply,'submit')
    clear()
    area.show_all()
    area.hide()
    return area,clear
