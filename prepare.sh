#!/usr/bin/env bash
# Only in a disposable trusted Linux VM. No tablet, USB passthrough or host disks.
set -euo pipefail
umask 077
fail() { echo "STOP F4: $*" >&2; exit 2; }
[[ $# == 2 && $EUID == 0 && $(uname -s) == Linux ]] || fail "root, Linux VM, INPUT NEW_OUTPUT"
for x in simg2img blkid btrfs fsck.fat mount mountpoint umount sha256sum; do command -v "$x" >/dev/null; done
src=$(realpath -e "$1")
[[ ! -e $2 && ! -L $2 ]] || fail "output exists"
for f in boot.img super.img userdata.simg SHA256SUMS; do
    [[ -f $src/$f && ! -L $src/$f ]] || fail "input"
done
(
    cd "$src"
    [[ $(stat -c %s boot.img) == 100663296 && $(stat -c %s super.img) == 268435456 ]]
    echo '45f923bc3980a8ba6e12ce606c30b4b08c2de48047626648a3d1861c95d2a58f  boot.img' | sha256sum -c -
    sha256sum userdata.simg super.img boot.img | cmp - SHA256SUMS
)
mkdir -- "$2"
cd -- "$2"
cp -- "$src/boot.img" boot_a.img
cp -- "$src/super.img" armada_esp.img
simg2img "$src/userdata.simg" armada_root.raw
[[ $(stat -c %s armada_root.raw) == 17179869184 ]]
fsck.fat -n armada_esp.img
btrfs check --readonly armada_root.raw
uuid=$(blkid -p -s UUID -o value armada_root.raw)
[[ $uuid =~ ^[0-9a-f-]{36}$ ]]
mnt=$(mktemp -d)
cleanup() {
    if mountpoint -q "$mnt"; then umount "$mnt" || return 1; fi
    rmdir "$mnt"
}
trap cleanup EXIT
mount -t vfat -o loop,ro,nodev,nosuid,noexec armada_esp.img "$mnt"
for f in EFI/BOOT/BOOTAA64.EFI Image initramfs.img dtb/sm8650-lenovo-tb321fu.dtb boot/grub/grub.cfg; do
    [[ -s $mnt/$f ]] || fail "ESP incomplete"
done
cfg=$mnt/boot/grub/grub.cfg
grep -Fq '20261218.be69b57' "$cfg"
awk -v uuid="$uuid" '$1=="linux" {n++; ok=0; for(i=1;i<=NF;i++) if($i ~ /^root=/) {
    if($i!="root=UUID="uuid) exit 1; ok++
} if(ok!=1) exit 1} END {if(!n) exit 1}' "$cfg"
umount "$mnt"
units=(tb321fu-grub-sync.service ostree-finalize-staged.service)
override() { printf '[Service]\nEnvironment=SUPER=/dev/disk/by-partlabel/armada_esp\n'; }
mount -t btrfs -o loop,rw,subvol=root,nodev,nosuid,noexec armada_root.raw "$mnt"
deploy=("$mnt"/ostree/deploy/default/deploy/*.0)
[[ ${#deploy[@]} == 1 && -d ${deploy[0]} ]]
d=${deploy[0]}
e=$d/etc/systemd/system
[[ $(realpath -e "$e") == "$e" ]]
grep -Fq 'for p in boot_a boot_b' "$d/usr/libexec/tb321fu/mark-boot-successful"
grep -Fq 'SUPER="${SUPER:-' "$d/usr/libexec/tb321fu/grub-sync"
for u in "${units[@]}"; do
    dir=$e/$u.d
    [[ ! -L $dir ]]
    mkdir -p -m 755 "$dir"
    (set -C; override > "$dir/80-armada-esp.conf")
    chmod 644 "$dir/80-armada-esp.conf"
done
ln -sT /dev/null "$e/bootc-generic-growpart.service"
sync
umount "$mnt"
mount -t btrfs -o loop,ro,nologreplay,subvol=root,nodev,nosuid,noexec armada_root.raw "$mnt"
for u in "${units[@]}"; do override | cmp - "$e/$u.d/80-armada-esp.conf"; done
[[ $(readlink "$e/bootc-generic-growpart.service") == /dev/null ]]
umount "$mnt"
btrfs check --readonly armada_root.raw
printf '%s\n' "$uuid" > ROOT_UUID
sha256sum armada_root.raw armada_esp.img boot_a.img > SHA256SUMS
echo "F4 local image checks complete. Review offline. No switch tool installed."
