# F4 构建输入与检查

构建只在一次性、隔离、无平板直通的 ARM64 Linux 环境进行。本仓不附带固件、镜像或上游源码。`build.sh` 与 `prepare.sh` 在当前版本只做过 Bash 语法检查，未在本轮实际执行构建。

## 固定输入（与 `build.sh` 一致）

| 对象 | 固定值 |
| --- | --- |
| 源码 | `enij90/armada-tb321fu` 提交 `be69b5721fe5e72f9557eecfdff93644ce6e0bea` |
| OCI 镜像 | `ghcr.io/enij90/armada-tb321fu@sha256:ee9d665f2f5e7dd7329e0850a5876d82abbf8a625a08a2097dff8802a3719ec4` |
| 签名公钥 | 仓库内 `system_files/etc/pki/containers/armada-tb321fu.pub`，SHA-256 `40e4f509cebb0ce1ac870285224266229cf875994e60dd995ef576c7a0d3360b` |
| P6 资产 | release `v20261119.ded51d5` 的 `boot.img`（SHA-256 `45f923bc…a58f`）与 `super.img`（SHA-256 `9884022c…9855`） |
| 构建标识 | `20261218.be69b57` |

完整哈希、下载地址与验签命令见 `build.sh`。不要用 `latest`、浮动标签或旧版 `userdata.simg` 代替；任一步失败即停，不改用其他来源重试。

## 依赖清单

- 工具：`git curl cosign ostree skopeo btrfs mkfs.vfat fsck.fat fdtput simg2img img2simg losetup`、`python3`（3.11+ 自带 `tomllib`）、`mount umount blkid sha256sum awk cmp stat realpath`。
- 内核/环境：aarch64、loop 设备、vfat 与 `nls_utf8`、Btrfs、`/dev/fd`。
- 空间：`/var/tmp` 至少 80 GiB 空闲；构建期间不接平板。
- 构建后 `prepare.sh` 会核对 `boot.img` 100663296 字节、`super.img` 268435456 字节、`userdata.simg` 展开 17179869184 字节，检查 FAT 与 Btrfs、GRUB 根 UUID、两处 SUPER 覆盖（`tb321fu-grub-sync`、`ostree-finalize-staged`）并屏蔽 `bootc-generic-growpart.service`。

## 只读预检

在没有平板的隔离环境里先运行只读命令，再决定是否构建：

```sh
uname -m && uname -s
for x in git curl cosign ostree skopeo btrfs mkfs.vfat fsck.fat fdtput simg2img img2simg losetup python3; do command -v "$x" || echo "missing $x"; done
df -B1 --output=avail /var/tmp | tail -1
ls /dev/loop-control /dev/disk/by-partlabel/boot_a 2>&1
```

## 构建后离线检查

`prepare.sh` 只在一次性可信 VM 运行。产物带出到私有目录后运行 `python workshop.py images <payload>`；只有长度、ESP 签名、Btrfs 超级块与 UEFI 加载器哈希都通过，才进入布局与 F5 审核。`python review.py` 打印的本机偏移与摘要不可复制到聊天或仓库。
