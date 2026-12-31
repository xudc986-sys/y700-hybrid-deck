"""Print private F5 offsets and digests for review only. No device access or writes."""
import argparse
from pathlib import Path
import sys
from checkpoint import verify
from workshop import (need, digest, snapshot, check_transition, images, B, RAW,
                      decode, SNAP, candidate)


def review(old_dir, new_dir, payload):
    verify(old_dir)
    old,new = snapshot(old_dir),snapshot(new_dir)
    check_transition(old,new,300)
    for name in SNAP:
        prev = (old_dir/name).read_bytes()
        want = candidate(prev,new[0][2],"backup" in name) if name.endswith("0.bin") else prev
        need((new_dir/name).read_bytes() == want,"unexpected header, padding or MBR change")
    images(payload)
    rows = (payload/"SHA256SUMS").read_text(encoding="ascii").splitlines()
    need(len(rows)==3 and set(rows)=={digest(payload/k)+"  "+k for k in RAW},"payload manifest")
    parts = decode(new[0][2])
    print("LOCAL ONLY. This is a review, not permission to flash.")
    print("LUN0 bytes", (old[0][0]+1)*B, "block size", B)
    for name,at,n in (("gpt_backup0.bin",old[0][0]-4,5),("gpt_main0.bin",0,6)):
        print(name,"seek",at,"blocks",n,"before",digest(old_dir/name),"after",digest(new_dir/name))
    print("STOP for stock recovery reset and B verification. userdata bytes",
          (parts["userdata"][2]-parts["userdata"][1]+1)*B)
    for name in ("armada_root","armada_esp","boot_a"):
        file = name+(".raw" if name=="armada_root" else ".img")
        lun = 4 if name=="boot_a" else 0
        i,a,b = decode(new[lun][2])[name]
        need(RAW[file] <= (b-a+1)*B, "image does not fit")
        print(file,"target",name,("sde" if lun==4 else "sda")+str(i),"partition bytes",(b-a+1)*B,
              "4MiB blocks from start",RAW[file]//4194304,"SHA256",digest(payload/file))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("original","plan","payload"):
        parser.add_argument(k,type=Path)
    args = parser.parse_args()
    try:
        review(args.original,args.plan,args.payload)
    except (ValueError,OSError):
        print("STOP F5: check backups, plan, image signatures, lengths and SHA256SUMS")
        sys.exit(2)
