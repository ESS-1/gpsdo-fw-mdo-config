#!/usr/bin/env python3
"""
update_crc.py: Calculates default STM32 hardware CRC32 (CRC-32/MPEG-2 over
32-bit LE words) and patches the 4-byte CRC slot in both .bin and .elf
(validating everything before writing either file).

Examples:
  update_crc.py .crc32 app.bin app.elf
  update_crc.py .rom_crc32 bootloader.bin bootloader.elf
  update_crc.py .boot_data_crc32 bootloader.bin bootloader.elf --start-section .boot_data
  update_crc.py .boot_data_crc32 bootloader.bin bootloader.elf --start-addr 0x08003400
"""

import argparse
import struct
import sys
from pathlib import Path
from typing import Optional

ELF_MAGIC = b'\x7fELF'
ELFCLASS32, ELFDATA2LSB = 1, 1
PT_LOAD = 1
SHT_PROGBITS, SHT_NOBITS = 1, 8
SHF_ALLOC = 0x2


def stm32_crc32(data: bytes) -> int:
    """Default STM32 hardware CRC32 (CRC-32/MPEG-2): poly=0x04C11DB7, init=0xFFFFFFFF, u32 LE, no final XOR."""
    if len(data) % 4 != 0:
        raise ValueError(f"Payload size ({len(data)} bytes) must be a multiple of 4!")

    crc = 0xFFFFFFFF
    poly = 0x04C11DB7
    for i in range(0, len(data), 4):
        crc ^= struct.unpack_from('<I', data, i)[0]
        for _ in range(32):
            crc = (((crc << 1) ^ poly) if (crc & 0x80000000) else (crc << 1)) & 0xFFFFFFFF
    return crc


def parse_elf32_le(data: bytes, path: Path) -> tuple[dict[str, list[tuple[int, int, int, int, int]]], int]:
    """Returns (sections_by_name, min_load_addr) for a 32-bit little-endian ELF."""
    if len(data) < 52 or data[:4] != ELF_MAGIC:
        raise ValueError(f"{path} is not a valid ELF file")
    if data[4] != ELFCLASS32 or data[5] != ELFDATA2LSB:
        raise ValueError(f"{path} must be 32-bit little-endian ELF (class={data[4]}, data={data[5]})")

    e_phoff, e_shoff = struct.unpack_from('<II', data, 28)
    e_phentsize, e_phnum = struct.unpack_from('<HH', data, 42)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', data, 46)

    if e_shnum == 0 or e_shentsize < 24 or e_shoff + e_shnum * e_shentsize > len(data):
        raise ValueError(f"Invalid section header table in {path}")
    if e_shstrndx >= e_shnum:
        raise ValueError(f"Invalid e_shstrndx ({e_shstrndx}) in {path}")

    shstr_hdr = e_shoff + e_shstrndx * e_shentsize
    shstr_off, shstr_size = struct.unpack_from('<II', data, shstr_hdr + 16)
    shstr_end = shstr_off + shstr_size
    if shstr_end > len(data):
        raise ValueError(f"Invalid section string table bounds in {path}")

    # sections[name] = list of (sh_type, sh_flags, sh_addr, sh_offset, sh_size)
    sections: dict[str, list[tuple[int, int, int, int, int]]] = {}
    for i in range(e_shnum):
        name_idx, sh_type, sh_flags, sh_addr, sh_offset, sh_size = struct.unpack_from(
            '<IIIIII', data, e_shoff + i * e_shentsize
        )
        name_start = shstr_off + name_idx
        if name_start >= shstr_end:
            continue
        nul = data.find(b'\x00', name_start, shstr_end)
        name = data[name_start:(shstr_end if nul == -1 else nul)].decode('ascii', errors='ignore')
        if name:
            sections.setdefault(name, []).append((sh_type, sh_flags, sh_addr, sh_offset, sh_size))

    load_addrs: list[int] = []
    if e_phoff > 0 and e_phentsize >= 32 and e_phoff + e_phnum * e_phentsize <= len(data):
        for i in range(e_phnum):
            p_type, _p_off, _p_vaddr, p_paddr, p_filesz = struct.unpack_from(
                '<IIIII', data, e_phoff + i * e_phentsize
            )
            if p_type == PT_LOAD and p_filesz > 0:
                load_addrs.append(p_paddr)

    if not load_addrs:
        load_addrs = [
            s[2] for items in sections.values() for s in items
            if s[0] == SHT_PROGBITS and (s[1] & SHF_ALLOC) and s[4] > 0
        ]
    if not load_addrs:
        raise ValueError(f"No loadable segments found in {path}")

    return sections, min(load_addrs)


def get_unique_section(
    sections: dict[str, list[tuple[int, int, int, int, int]]],
    name: str,
) -> tuple[int, int, int, int, int]:
    matches = sections.get(name)
    if not matches:
        raise RuntimeError(f"Section '{name}' not found in ELF! Check linker script.")
    if len(matches) > 1:
        raise ValueError(f"Section '{name}' appears {len(matches)} times in ELF!")
    return matches[0]


def resolve_layout(
    bin_size: int,
    crc_name: str,
    crc_addr: int,
    sections: dict[str, list[tuple[int, int, int, int, int]]],
    min_load_addr: int,
    start_addr_opt: Optional[int],
    start_section_opt: Optional[str],
    bin_base_opt: Optional[int],
) -> tuple[int, int, int, int]:
    if bin_size < 4:
        raise ValueError(f"Binary size ({bin_size} bytes) must be at least 4 bytes!")

    if bin_base_opt is not None:
        bin_base = bin_base_opt
    elif 0 <= crc_addr - min_load_addr <= bin_size - 4:
        bin_base = min_load_addr
    else:
        bin_base = crc_addr - (bin_size - 4)

    crc_off = crc_addr - bin_base
    if crc_off < 0 or crc_off + 4 > bin_size:
        raise ValueError(
            f"CRC section '{crc_name}' (0x{crc_addr:08X}) is outside binary "
            f"[0x{bin_base:08X} .. 0x{bin_base + bin_size:08X})"
        )

    if start_section_opt is not None:
        sh_type, sh_flags, start_addr, _off, _sz = get_unique_section(sections, start_section_opt)
        if sh_type == SHT_NOBITS or not (sh_flags & SHF_ALLOC):
            raise ValueError(f"Start section '{start_section_opt}' must be an allocated non-NOBITS section!")
    elif start_addr_opt is not None:
        start_addr = start_addr_opt
    else:
        start_addr = bin_base

    start_off = start_addr - bin_base
    if start_off < 0 or start_off >= crc_off:
        raise ValueError(
            f"Invalid payload range [0x{start_addr:08X} .. 0x{crc_addr:08X}) "
            f"for binary [0x{bin_base:08X} .. 0x{bin_base + bin_size:08X})"
        )

    return bin_base, start_addr, start_off, crc_off


def _parse_int(value: str) -> int:
    try:
        return int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid address: '{value}'") from exc


def main():
    parser = argparse.ArgumentParser(description="Compute default STM32 hardware CRC32 and patch .bin and .elf.")
    parser.add_argument("section_name", help="4-byte CRC section name in ELF (e.g. .crc32, .rom_crc32)")
    parser.add_argument("bin_path", type=Path, help="Path to firmware .bin file")
    parser.add_argument("elf_path", type=Path, help="Path to firmware .elf file")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--start-addr", type=_parse_int, help="Flash start address of payload (e.g. 0x08003400)")
    group.add_argument("--start-section", help="ELF section where payload starts (e.g. .boot_data)")
    parser.add_argument("--bin-base", type=_parse_int, help="Flash address of byte 0 in .bin (auto if omitted)")
    args = parser.parse_args()

    if not args.bin_path.is_file():
        raise FileNotFoundError(f"{args.bin_path} not found!")
    if not args.elf_path.is_file():
        raise FileNotFoundError(f"{args.elf_path} not found!")

    bin_data = args.bin_path.read_bytes()
    elf_data = args.elf_path.read_bytes()

    sections, min_load_addr = parse_elf32_le(elf_data, args.elf_path)
    sh_type, _sh_flags, crc_addr, crc_elf_off, crc_size = get_unique_section(sections, args.section_name)
    if sh_type == SHT_NOBITS:
        raise ValueError(f"Section '{args.section_name}' is SHT_NOBITS and has no bytes in ELF!")
    if crc_size != 4:
        raise ValueError(f"Section '{args.section_name}' size is {crc_size}, expected 4 bytes!")
    if crc_elf_off < 52 or crc_elf_off + 4 > len(elf_data):
        raise ValueError(f"Section '{args.section_name}' offset 0x{crc_elf_off:X} is out of valid ELF bounds!")

    bin_base, start_addr, start_off, crc_off = resolve_layout(
        len(bin_data), args.section_name, crc_addr, sections, min_load_addr,
        args.start_addr, args.start_section, args.bin_base,
    )

    payload = bin_data[start_off:crc_off]
    crc_val = stm32_crc32(payload)
    crc_bytes = struct.pack('<I', crc_val)

    # Patch .elf before .bin so .bin mtime >= .elf mtime (avoids unnecessary Make rebuilds)
    with open(args.elf_path, 'r+b') as f:
        f.seek(crc_elf_off)
        f.write(crc_bytes)
    with open(args.bin_path, 'r+b') as f:
        f.seek(crc_off)
        f.write(crc_bytes)

    print(f"[CRC] Bin base:      0x{bin_base:08X}")
    print(f"[CRC] Payload range: 0x{start_addr:08X} .. 0x{crc_addr:08X} ({len(payload)} bytes)")
    print(f"[CRC] Computed CRC32: 0x{crc_val:08X}")
    print(f"[CRC] Patched {args.bin_path.name} @ 0x{crc_off:X}, {args.elf_path.name} ({args.section_name}) @ 0x{crc_elf_off:X}")


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
