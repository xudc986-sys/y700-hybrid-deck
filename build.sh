#!/usr/bin/env bash
# Fresh disposable Fedora aarch64 VM only. Review pinned source before running as root.
set -euo pipefail
umask 077
[[ $EUID == 0 && $(uname -m) == aarch64 && $(uname -s) == Linux ]]
[[ ! -e /dev/disk/by-partlabel/boot_a && ! -e /dev/disk/by-partlabel/boot_b ]]
for tool in git curl cosign ostree skopeo btrfs mkfs.vfat fsck.fat fdtput simg2img img2simg losetup; do
    command -v "$tool" >/dev/null
done
python3 -c "import tomllib"
losetup -f >/dev/null
[[ $(df -B1 --output=avail /var/tmp | tail -1) -ge 85899345920 ]]
w=$(mktemp -d /var/tmp/deck.XXXXXXXX)
echo "Private work directory: $w"
cd "$w"
up=https://github.com/enij90/armada-tb321fu
rev=be69b5721fe5e72f9557eecfdff93644ce6e0bea
ref=ghcr.io/enij90/armada-tb321fu@sha256:ee9d665f2f5e7dd7329e0850a5876d82abbf8a625a08a2097dff8802a3719ec4
git init -q source
git -C source fetch --depth=1 "$up.git" "$rev"
git -C source checkout --detach FETCH_HEAD
[[ $(git -C source rev-parse HEAD) == "$rev" ]]
echo '40e4f509cebb0ce1ac870285224266229cf875994e60dd995ef576c7a0d3360b  source/system_files/etc/pki/containers/armada-tb321fu.pub' | sha256sum -c -
cosign verify --key source/system_files/etc/pki/containers/armada-tb321fu.pub "$ref" >/dev/null
for file in boot.img super.img; do
    curl --proto '=https' --proto-redir '=https' -fsSL -o "$file" "$up/releases/download/v20261119.ded51d5/$file"
done
echo '45f923bc3980a8ba6e12ce606c30b4b08c2de48047626648a3d1861c95d2a58f  boot.img' | sha256sum -c -
echo '9884022ca1ffd6e1895ce5ec9d5796722cec1541755f53dd63ce32b8d0759855  super.img' | sha256sum -c -
src=$w/repo
ostree --repo="$src" init --mode=bare
# Signature already verified for this exact digest. Never use a floating tag as input.
ostree container image pull "$src" "ostree-unverified-registry:$ref"
mapfile -t refs < <(ostree --repo="$src" refs | grep '^ostree/container/image/')
[[ ${#refs[@]} == 1 ]]
commit=$(ostree --repo="$src" rev-parse "${refs[0]}")
ostree --repo="$src" fsck
unset SIZE REPORT EXTRA_KARGS ORIGIN_REF
OUT="$w/install" SRC_REPO="$src" TEMPLATE_SUPER="$w/super.img" BOOT_IMG="$w/boot.img" \
    bash source/tb321fu/mk-install-images.sh "$commit" 20261218.be69b57
(cd install && sha256sum -c SHA256SUMS)
echo "F4 single-system inputs only: $w/install. Do not flash. Continue with prepare.sh."
