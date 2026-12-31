#!/usr/bin/env bash
# Run as root on the tablet in Linux (Armada A). Reads only; writes new files
# under a new private directory on a mounted volume. Stops when the UFS boot LUN
# cannot be read. Never switch slots when this script reports unverified.
set -eu
umask 077
[[ $# == 1 && $EUID == 0 && $(uname -m) == aarch64 && $1 == /* ]] || {
    echo "STOP: need root, aarch64 and an absolute new output directory." >&2
    exit 2
}
here=$(cd -- "$(dirname -- "$0")" && pwd)
[[ -f $here/flash/blocks.py && -d $here/flash ]] || {
    echo "STOP: run from the repository checkout (flash/blocks.py missing)." >&2
    exit 2
}
[[ $(readlink -e /dev/disk/by-partlabel/boot_a) == /dev/sde11 ]]
[[ $(readlink -e /dev/disk/by-partlabel/armada_root) == /dev/sda18 ]]

# Android exposes only /sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc/attributes/boot_lun_enabled.
# Mainline Armada kernels may move the same attribute or keep it root-only, so accept
# exactly one readable candidate and otherwise fail unverified.
check_lun() {
    local -a paths=()
    local p
    shopt -s nullglob
    for p in \
        /sys/bus/platform/drivers/ufshcd-qcom/1d84000.ufshc/attributes/boot_lun_enabled \
        /sys/bus/platform/drivers/*/*/attributes/boot_lun_enabled \
        /sys/bus/platform/devices/*/attributes/boot_lun_enabled \
        /sys/class/ufs/*/boot_lun_enabled; do
        [[ -e $p ]] && paths+=("$p")
    done
    shopt -u nullglob
    local -a unique=()
    for p in "${paths[@]}"; do
        [[ " ${unique[*]-} " == *" $p "* ]] || unique+=("$p")
    done
    if [[ ${#unique[@]} != 1 || ! -r ${unique[0]} ]]; then
        echo "STOP: UFS boot LUN attribute missing or ambiguous (found ${#unique[@]})." >&2
        echo "Next: verify boot LUN read-only with another trusted method; keep B and do not switch slots." >&2
        return 2
    fi
    local value
    value=$(cat -- "${unique[0]}") || return 2
    if [[ ! $value =~ ^(0x0*1|1)$ ]]; then
        echo "STOP: UFS boot LUN is not A (expected 1). Do not switch slots." >&2
        return 2
    fi
}
check_lun || exit 2

mkdir -- "$1"
cd -- "$1"
i=0
ends=(123365375 2047 2047 8191 1572863 8191)
for dev in /dev/sd{a..f}; do
    [[ -b $dev && $(blockdev --getss "$dev") == 4096 ]]
    end=${ends[i]}
    [[ $(blockdev --getsize64 "$dev") == $(((end+1)*4096)) ]]
    python3 -B "$here/flash/blocks.py" "$dev" "gpt_main$i.bin" 0 6
    python3 -B "$here/flash/blocks.py" "$dev" "gpt_backup$i.bin" $((end-4)) 5
    i=$((i+1))
done
check_lun || exit 2
echo "Run slot.py on these private files before proceeding."
