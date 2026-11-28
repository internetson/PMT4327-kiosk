"""Сборка минимального статического ARM32 ELF-бинарника (140 байт),
вызывающего системный вызов reboot(LINUX_REBOOT_CMD_RESTART2, "alarm").
"""
import struct


def build_charger_reboot(output_path: str = "charger_reboot") -> None:
    """Создаёт ARM32 ELF32-файл для выхода из режима зарядки в обычный Android."""
    # ARMv7 LE код по виртуальному адресу 0x10054:
    #   ldr r0, =0xfee1dead   (LINUX_REBOOT_MAGIC1)
    #   ldr r1, =0x28121969   (LINUX_REBOOT_MAGIC2)
    #   ldr r2, =0xa1b2c3d4   (LINUX_REBOOT_CMD_RESTART2)
    #   add r3, pc, #28       (указатель на строку "alarm\0")
    #   mov r7, #88           (__NR_reboot на ARM32 EABI)
    #   svc #0
    #   mov r7, #1            (__NR_exit на случай запуска без прав root)
    #   svc #0
    code = (
        struct.pack(
            "<9I",
            0xE59F001C,
            0xE59F101C,
            0xE59F201C,
            0xE28F301C,
            0xE3A07058,
            0xEF000000,
            0xE3A07001,
            0xEF000000,
            0xE1A00000,
        )
        + struct.pack("<3I", 0xFEE1DEAD, 0x28121969, 0xA1B2C3D4)
        + b"alarm\x00\x00\x00"
    )

    ehdr_size, phdr_size, vaddr = 52, 32, 0x10000
    entry = vaddr + ehdr_size + phdr_size
    filesz = ehdr_size + phdr_size + len(code)

    ehdr = struct.pack(
        "<16sHHIIIIIHHHHHH",
        b"\x7fELF\x01\x01\x01" + b"\x00" * 9,
        2,           # ET_EXEC
        40,          # EM_ARM
        1,           # EV_CURRENT
        entry,       # e_entry
        ehdr_size,   # e_phoff
        0,           # e_shoff
        0x05000200,  # ARM EABI5, soft-float
        ehdr_size,
        phdr_size,
        1,           # e_phnum
        0,
        0,
        0,
    )
    phdr = struct.pack(
        "<8I",
        1,       # PT_LOAD
        0,       # p_offset
        vaddr,   # p_vaddr
        vaddr,   # p_paddr
        filesz,  # p_filesz
        filesz,  # p_memsz
        5,       # PF_R | PF_X
        0x1000,  # p_align
    )

    with open(output_path, "wb") as f:
        f.write(ehdr + phdr + code)
    print(f"Создан {output_path}: {filesz} байт")


if __name__ == "__main__":
    build_charger_reboot()
