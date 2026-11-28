"""Патчинг раздела vendor (ext4) для автоматической перезагрузки из режима зарядки
и переподпись vendor + vbmeta с помощью avbtool.py.
"""
import hashlib
import os
import struct
import subprocess
import sys

VENDOR_ORIG_EXT4_SIZE = 309526528
VENDOR_PARTITION_SIZE = 314572800
VENDOR_SALT = "56ed88b0d1326e08c811b34f17ce0024a69e02bf2178caea447ab4626f4b6e56"
RSA_KEY = os.path.join("unisoc-unlock-main", "src", "unisoc_unlock", "rsa4096_vbmeta.pem")


def find_charge_offset(vendor_path: str) -> int:
    """Находит смещение первого блока данных файла /bin/charge в образе ext4."""
    with open(vendor_path, "rb") as f:
        sb = f.read(2048)[1024:]
        bsize = 1024 << struct.unpack("<I", sb[0x18:0x1C])[0]
        inodes_per_grp = struct.unpack("<I", sb[0x28:0x2C])[0]
        inode_size = struct.unpack("<H", sb[0x58:0x5A])[0]
        desc_size = struct.unpack("<H", sb[0xFE:0x100])[0] or 32

        def read_inode(ino: int) -> bytes:
            grp = (ino - 1) // inodes_per_grp
            idx = (ino - 1) % inodes_per_grp
            f.seek(bsize + grp * desc_size)
            itable_blk = struct.unpack("<I", f.read(desc_size)[8:12])[0]
            f.seek(itable_blk * bsize + idx * inode_size)
            return f.read(inode_size)

        def get_blocks(inode_data: bytes):
            size = struct.unpack("<I", inode_data[0x04:0x08])[0]
            eh_entries = struct.unpack("<H", inode_data[0x2A:0x2C])[0]
            blks = []
            for i in range(eh_entries):
                off = 0x34 + i * 12
                _, ee_len, ee_hi, ee_lo = struct.unpack("<IHHI", inode_data[off : off + 12])
                start = (ee_hi << 32) | ee_lo
                blks.extend(range(start, start + ee_len))
            return size, blks

        def find_entry(dir_ino: int, target: str) -> int | None:
            sz, blks = get_blocks(read_inode(dir_ino))
            data = b"".join((f.seek(b * bsize), f.read(bsize))[1] for b in blks)[:sz]
            pos = 0
            while pos < len(data):
                ino, rec_len, name_len, _ = struct.unpack("<IHBB", data[pos : pos + 8])
                if rec_len == 0:
                    break
                if data[pos + 8 : pos + 8 + name_len].decode("utf-8", "replace") == target:
                    return ino
                pos += rec_len
            return None

        bin_ino = find_entry(2, "bin")
        assert bin_ino is not None, "Каталог /bin не найден в vendor"
        charge_ino = find_entry(bin_ino, "charge")
        assert charge_ino is not None, "Файл /bin/charge не найден в vendor"
        _, blks = get_blocks(read_inode(charge_ino))
        return blks[0] * bsize


def patch_vendor() -> None:
    """Создаёт patched_vendor.img и vbmeta_custom.img."""
    charge_off = find_charge_offset("dump_vendor.img")
    print(f"Смещение /vendor/bin/charge: {hex(charge_off)}")

    with open("charger_reboot", "rb") as f:
        rb = f.read()

    with open("dump_vendor.img", "rb") as fi, open("patched_vendor.img", "wb") as fo:
        fo.write(fi.read(VENDOR_ORIG_EXT4_SIZE))

    with open("patched_vendor.img", "r+b") as f:
        f.seek(charge_off)
        f.write(rb)

    subprocess.run(
        [
            sys.executable,
            "avbtool.py",
            "add_hashtree_footer",
            "--image",
            "patched_vendor.img",
            "--partition_size",
            str(VENDOR_PARTITION_SIZE),
            "--partition_name",
            "vendor",
            "--hash_algorithm",
            "sha1",
            "--salt",
            VENDOR_SALT,
            "--do_not_generate_fec",
            "--algorithm",
            "SHA256_RSA4096",
            "--key",
            RSA_KEY,
        ],
        check=True,
    )

    subprocess.run(
        [
            sys.executable,
            "avbtool.py",
            "make_vbmeta_image",
            "--padding_size",
            "12288",
            "--algorithm",
            "SHA256_RSA4096",
            "--key",
            RSA_KEY,
            "--chain_partition",
            "boot:1:rsa4096_vbmeta.avbpub",
            "--chain_partition",
            "recovery:2:avb_keys/d9093b9a181bdb5731b44d60a9f850dc724e2874.avbpub",
            "--chain_partition",
            "system:3:avb_keys/e2c66ff8a1d787d7bf898711187bff150f691d27.avbpub",
            "--chain_partition",
            "vendor:4:rsa4096_vbmeta.avbpub",
            "--chain_partition",
            "w_modem:5:avb_keys/e93e7d91ba1a46b81a5f15129b4dc5769bf41f26.avbpub",
            "--chain_partition",
            "w_gdsp:6:avb_keys/e93e7d91ba1a46b81a5f15129b4dc5769bf41f26.avbpub",
            "--chain_partition",
            "pm_sys:7:avb_keys/e93e7d91ba1a46b81a5f15129b4dc5769bf41f26.avbpub",
            "--output",
            "vbmeta_custom_raw.img",
        ],
        check=True,
    )

    with open("vbmeta.img", "rb") as f:
        orig_hdr = bytearray(f.read(0x200))
    with open("vbmeta_custom_raw.img", "rb") as f:
        raw = f.read()
    os.remove("vbmeta_custom_raw.img")

    orig_hdr[8:40] = hashlib.sha256(raw).digest()
    with open("vbmeta_custom.img", "wb") as f:
        f.write(bytes(orig_hdr) + raw)
    print("Готово: patched_vendor.img и vbmeta_custom.img")


if __name__ == "__main__":
    patch_vendor()
