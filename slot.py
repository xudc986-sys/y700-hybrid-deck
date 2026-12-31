"""Check offline slot transitions relative to the same tablet's known good Android B.

Only the 29 slot pairs of the documented case are interpreted. Other layouts
report counts and stop; this tool never repairs a table.
"""
import argparse
from pathlib import Path
from workshop import snapshot, decode, need, gpt

FIELDS = (("types", 0, 16), ("ids", 16, 32), ("ranges", 32, 48),
          ("flags", 48, 56), ("names", 56, 128))


def summary(table, expected):
    return {name: sum(table[i+a:i+b] != expected[i+a:i+b]
                      for i in range(0, len(expected), 128))
            for name, a, b in FIELDS}


def check(before, after, phase):
    need(phase in ("selected", "booted", "returned"), "unknown phase")
    for i in (0, 1, 2, 3, 5):
        need(before[i] == after[i], "unexpected change outside LUN4")
    need(before[4][:2] == after[4][:2], "disk identity changed")
    b, a = before[4][2], after[4][2]
    p = decode(b)
    need(len(b) == len(a) == 96*128 and decode(a) == p, "LUN4 partition map or table size changed")
    pairs = [(name, name[:-1]+"b") for name in p if name.endswith("_a")]
    need(len(pairs) == 29, "expected 29 _a/_b pairs, found %d" % len(pairs))
    need(all(y in p for x, y in pairs), "slot pair missing a partner")
    expected = bytearray(b)
    # Each slot change must use its partner's type, even when both types are identical.
    for x, y in pairs:
        j, k = ((p[name][0]-1)*128 for name in (x, y))
        if phase != "returned":
            expected[j:j+16], expected[k:k+16] = b[k:k+16], b[j:j+16]
            expected[j+54] = 0x77 if x == "boot_a" and phase == "booted" else 0x3f
            expected[k+54] = 0x73 if y == "boot_b" else 0x7b
        else:
            expected[j+54] = 0x73 if x == "boot_a" else 0x3b
            expected[k+54] = 0x77 if y == "boot_b" else 0x7f
    if a != expected:
        d = summary(a, expected)
        need(False, "unexpected GPT for phase %s: types=%d flags=%d ranges=%d ids=%d names=%d"
             % (phase, d["types"], d["flags"], d["ranges"], d["ids"], d["names"]))


def run(base, current, phase):
    before = snapshot(base)
    need(list(decode(before[0][2]))[-2:] == ["armada_esp", "armada_root"], "need installed B")
    check(before, [gpt.pair(current, "", i) for i in range(6)], phase)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("current", type=Path)
    cli.add_argument("phase", choices=["selected", "booted", "returned"])
    a = cli.parse_args()
    try:
        run(a.base, a.current, a.phase)
        print("F6: expected GPT only. Verify UFS boot LUN, bootability and cold boot separately.")
    except (ValueError, OSError) as ex:
        reason = str(ex) if type(ex) is ValueError and len(str(ex)) < 140 else "unexpected GPT or input"
        print("STOP F6: do not switch.", reason, "- inspect local GPT differences and boot state.")
        raise SystemExit(2)
