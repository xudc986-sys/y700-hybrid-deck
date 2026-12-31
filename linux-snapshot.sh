#!/usr/bin/env bash
# Run as root on the tablet in Linux. Writes only new files on a private mounted volume.
set -eu
umask 077
[[ $# == 1 && $EUID == 0 && $(uname -m) == aarch64 && $1 == /* ]]
[[ $(readlink -e /dev/disk/by-partlabel/boot_a) == /dev/sde11 ]]
[[ $(readlink -e /dev/disk/by-partlabel/armada_root) == /dev/sda18 ]]
luns=(/sys/bus/platform/drivers/*/*/attributes/boot_lun_enabled)
check_lun() {
    if [[ ${#luns[@]} == 1 && -r ${luns[0]} ]]; then
        [[ $(cat "${luns[0]}") =~ ^(0x0*1|1)$ ]] || exit 2
    else
        echo "UFS LUN unverified. STOP before switching. Check independently." >&2
    fi
}
check_lun
mkdir -- "$1"
cd -- "$1"
i=0
ends=(123365375 2047 2047 8191 1572863 8191)
for dev in /dev/sd{a..f}; do
    [[ -b $dev && $(blockdev --getss "$dev") == 4096 ]]
    end=${ends[i]}
    [[ $(blockdev --getsize64 "$dev") == $(((end+1)*4096)) ]]
    dd if="$dev" of="gpt_main$i.bin" bs=4096 count=6 iflag=fullblock oflag=excl status=none
    dd if="$dev" of="gpt_backup$i.bin" bs=4096 skip=$((end-4)) count=5 iflag=fullblock oflag=excl status=none
    i=$((i+1))
done
check_lun
echo "Run slot.py on these private files before proceeding."
