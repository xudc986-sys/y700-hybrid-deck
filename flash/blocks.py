"""Exclusive fixed-size slice copies. Shared by the Linux snapshot script and tests.

Only regular files or block devices are read. Destination files are created
exclusively and verified by reading them back, so an existing file is never
overwritten and a failed copy never leaves a file that looks complete.
"""
import argparse
import os
from pathlib import Path
import sys

BLOCK = 4096


class SliceError(ValueError):
    pass


def read_slice(src, offset_blocks, count_blocks, block=BLOCK):
    """Return exactly count_blocks * block bytes starting at offset_blocks."""
    if offset_blocks < 0 or count_blocks <= 0 or block <= 0:
        raise SliceError("bad range")
    length = count_blocks * block
    with open(src, "rb", buffering=0) as handle:
        handle.seek(offset_blocks * block)
        parts = []
        remaining = length
        while remaining:
            chunk = handle.read(remaining)
            if not chunk:
                raise SliceError("short read")
            parts.append(chunk)
            remaining -= len(chunk)
    data = b"".join(parts)
    if len(data) != length:
        raise SliceError("short read")
    return data


def copy_exclusive(src, dest, offset_blocks, count_blocks, block=BLOCK):
    """Copy one slice to a brand-new file at dest; fail if dest already exists."""
    dest = Path(dest)
    data = read_slice(src, offset_blocks, count_blocks, block)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(dest, flags, 0o600)
    except FileExistsError:
        raise FileExistsError("destination exists") from None
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        with dest.open("rb") as check:
            if check.read() != data:
                raise SliceError("readback mismatch")
    except BaseException:
        try:
            dest.unlink()
        except OSError:
            pass
        raise
    return len(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("offset_blocks", type=int)
    parser.add_argument("count_blocks", type=int)
    parser.add_argument("--block", type=int, default=BLOCK)
    args = parser.parse_args(argv)
    try:
        size = copy_exclusive(args.source, args.destination, args.offset_blocks,
                              args.count_blocks, args.block)
    except (OSError, SliceError, ValueError) as err:
        reason = "destination exists" if isinstance(err, FileExistsError) else (
            str(err) if isinstance(err, SliceError) else type(err).__name__)
        print("STOP blocks:", reason, file=sys.stderr)
        return 2
    print("copied", size, "bytes to", args.destination)
    return 0


if __name__ == "__main__":
    sys.exit(main())
