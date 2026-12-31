"""Read six pairs of GPT headers and tables over one authorized Android USB transport."""
import argparse
from pathlib import Path
import subprocess
import sys

if __package__:
    from . import probe, gpt
else:
    import probe
    import gpt


def capture(folder, run=probe.adb, call=subprocess.run):
    root = Path(__file__).resolve().parents[1]
    folder = folder.resolve()
    gpt.require(folder != root and root not in folder.parents)
    tid = None

    def pinned(*args):
        nonlocal tid
        if args[0] == "-t":
            gpt.require(tid is None or tid == args[1])
            tid = args[1]
        return run(*args)

    def ready():
        report = probe.probe(pinned)
        gpt.require(probe.ok(report) and report["lock"] == "unlocked" and tid is not None)

    def read(cmd):
        p = call(["adb", "-t", tid, "exec-out", "su", "-c", "'" + cmd + "'"],
                 capture_output=True, timeout=25)
        gpt.require(not p.returncode and not p.stderr)
        return p.stdout

    ready()
    gpt.require(read("id -u").strip() == b"0")
    data = {}
    for i, letter in enumerate("abcdef"):
        disk = "/dev/block/sd" + letter
        gpt.require(read("blockdev --getss " + disk).strip() == b"4096")
        length = int(read("blockdev --getsize64 " + disk))
        end = length // gpt.BLOCK - 1
        gpt.require(length % gpt.BLOCK == 0 and 300 < end < 150000000)
        pair = []
        for name, skip, count in (("main", 0, 6), ("backup", end-4, 5)):
            buf = read(f"dd if={disk} bs=4096 skip={skip} count={count} 2>/dev/null")
            pair.append(gpt.parse(buf, name == "backup"))
            data[f"gpt_{name}{i}.bin"] = buf
        gpt.require(pair[0] == pair[1] and pair[0][0] == end)
    ready()
    folder.mkdir(mode=0o700)
    for name, buf in data.items():
        with (folder / name).open("xb") as out:
            out.write(buf)
        gpt.require((folder / name).read_bytes() == buf)
    return gpt.check(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        sys.exit(capture(parser.parse_args().folder))
    except (OSError, ValueError, subprocess.SubprocessError):
        print("STOP F3: verify F0, root access, GPT format and a new private folder outside repo.")
        sys.exit(2)
