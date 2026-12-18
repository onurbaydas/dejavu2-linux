#!/usr/bin/env python3
"""
Clones Bottles' `soda-11.0-10` Wine runner into `soda-11.0-10-dejavu2` (using hardlinks
so existing bottles remain untouched and almost zero disk space is used) and implements
two missing standard Microsoft Win32 API features in 32-bit Wine DLLs:

1. `bcrypt.dll` (`BCryptDeriveKey` with `BCRYPT_KDF_HASH`):
   Adds support for `KDF_SECRET_APPEND` (`BufferType == 2`), which Wine's `derive_key_hash`
   otherwise ignores with `fixme:bcrypt:derive_key_hash buffer type 2 not supported`.

2. `kernelbase.dll` (`QueryThreadCycleTime`):
   Replaces Wine's `ERROR_CALL_NOT_IMPLEMENTED` stub with a thread-safe implementation
   backed by `GetThreadTimes` + `GetSystemTimeAsFileTime`, clearing stale PE `.reloc`
   entries so ASLR relocation works cleanly.
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


DEFAULT_RUNNERS_DIR = Path.home() / ".var/app/com.usebottles.bottles/data/bottles/runners"


def assemble_x86_32(asm_source: str) -> bytes:
    with tempfile.TemporaryDirectory() as td:
        s_path = os.path.join(td, "stub.s")
        o_path = os.path.join(td, "stub.o")
        b_path = os.path.join(td, "stub.bin")
        with open(s_path, "w", encoding="utf-8") as f:
            f.write(asm_source)
        subprocess.check_call(["as", "--32", s_path, "-o", o_path])
        subprocess.check_call(["objcopy", "-O", "binary", "-j", ".text", o_path, b_path])
        with open(b_path, "rb") as f:
            return f.read()


def parse_pe_sections(data: bytes | bytearray):
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", data, pe_off + 20)[0]
    image_base = struct.unpack_from("<I", data, pe_off + 24 + 28)[0]
    sec_off = pe_off + 24 + opt_sz
    secs = []
    for i in range(num_sec):
        s = sec_off + i * 40
        name = bytes(data[s : s + 8]).rstrip(b"\x00").decode("ascii", errors="replace")
        vsz, va, rsz, ra = struct.unpack_from("<IIII", data, s + 8)
        secs.append((name, vsz, va, rsz, ra, s))
    return pe_off, image_base, secs


def rva_to_offset(rva: int, secs) -> int:
    for _name, _vsz, sva, rsz, ra, _hdr in secs:
        if sva <= rva < sva + rsz:
            return ra + (rva - sva)
    raise ValueError(f"RVA {rva:#x} not mapped in PE sections")


def find_exports(data: bytes | bytearray, names: set[str]) -> dict[str, int]:
    pe_off, image_base, secs = parse_pe_sections(data)
    exp_rva, _exp_sz = struct.unpack_from("<II", data, pe_off + 0x78)
    eo = rva_to_offset(exp_rva, secs)
    _num_funcs, num_names, eat_rva, names_rva, ords_rva = struct.unpack_from("<IIIII", data, eo + 20)

    found: dict[str, int] = {}
    for i in range(num_names):
        nrva = struct.unpack_from("<I", data, rva_to_offset(names_rva, secs) + i * 4)[0]
        no = rva_to_offset(nrva, secs)
        end = data.find(b"\x00", no)
        fn_name = bytes(data[no:end]).decode("ascii", errors="replace")
        if fn_name in names:
            ord_idx = struct.unpack_from("<H", data, rva_to_offset(ords_rva, secs) + i * 2)[0]
            frva = struct.unpack_from("<I", data, rva_to_offset(eat_rva, secs) + ord_idx * 4)[0]
            found[fn_name] = image_base + frva
    return found


def patch_bcrypt(dll_path: Path) -> None:
    data = bytearray(dll_path.read_bytes())
    pe_off, image_base, secs = parse_pe_sections(data)
    text_name, vsz, va, rsz, ra, sec_hdr = secs[0]
    if text_name != ".text" or image_base != 0x10000000 or va != 0x1000 or ra != 0x1000:
        raise RuntimeError(f"Unexpected bcrypt.dll layout: base={image_base:#x}, sec0={text_name}")

    # Verify soda-11.0-10 derive_key_hash byte signatures before patching
    if bytes(data[0x22B0:0x22B5]) != bytes.fromhex("83f801744b"):
        raise RuntimeError("bcrypt.dll signature mismatch at 0x100022b0 (expected soda-11.0-10)")
    if bytes(data[0x25F0:0x25F5]) != bytes.fromhex("8954240889"):
        raise RuntimeError("bcrypt.dll signature mismatch at 0x100025f0 (expected soda-11.0-10)")

    asm = r"""
    .code32
    .globl _start
    _start:
        push %esi
        mov  0x8(%edi), %ebx
        mov  -0x88(%ebp), %ecx
        imul $12, %ecx, %eax
        lea  (%ebx,%eax,1), %esi

        xor  %eax, %eax
        mov  %ebx, %ecx
    1:  cmp  %esi, %ecx
        jae  2f
        cmpl $1, 4(%ecx)
        jne  3f
        add  (%ecx), %eax
    3:  add  $12, %ecx
        jmp  1b
    2:
        push %edx
        push %eax
        test %eax, %eax
        jz   4f
        test %edx, %edx
        jz   4f
        mov  -0x78(%ebp), %edi
        mov  %edx, %ecx
        push %esi
        lea  -1(%edi,%edx,1), %esi
        add  %eax, %edi
        lea  -1(%edi,%edx,1), %edi
        std
        rep movsb
        cld
        pop  %esi
    4:
        mov  -0x78(%ebp), %edi
        mov  %ebx, %edx
    5:  cmp  %esi, %edx
        jae  6f
        cmpl $1, 4(%edx)
        jne  7f
        mov  (%edx), %ecx
        test %ecx, %ecx
        jz   7f
        push %esi
        mov  8(%edx), %esi
        cld
        rep movsb
        pop  %esi
    7:  add  $12, %edx
        jmp  5b
    6:
        pop  %eax
        pop  %eax
        add  %eax, %edi

        mov  %ebx, %edx
    8:  cmp  %esi, %edx
        jae  9f
        cmpl $2, 4(%edx)
        jne  10f
        mov  (%edx), %ecx
        test %ecx, %ecx
        jz   10f
        push %esi
        mov  8(%edx), %esi
        cld
        rep movsb
        pop  %esi
    10: add  $12, %edx
        jmp  8b
    9:
        mov  %edi, %edx
        sub  -0x78(%ebp), %edx
        pop  %esi
    """
    stub_va = 0x10010100
    stub_off = 0x10100
    stub = assemble_x86_32(asm)
    jmp_back_disp = 0x10002398 - (stub_va + len(stub) + 5)
    stub += b"\xE9" + struct.pack("<i", jmp_back_disp)

    if any(b != 0 for b in data[stub_off : stub_off + len(stub)]):
        raise RuntimeError("Target code cave at 0x10010100 in bcrypt.dll is not empty")

    struct.pack_into("<I", data, sec_hdr + 8, max(vsz, 0xF400))
    struct.pack_into("<I", data, sec_hdr + 16, max(rsz, 0xF400))
    struct.pack_into("<I", data, pe_off + 24 + 64, 0)  # Clear PE CheckSum

    # Accept both BufferType == 1 (KDF_SECRET_PREPEND) and BufferType == 2 (KDF_SECRET_APPEND)
    data[0x22B0:0x22B5] = bytes.fromhex("83f802764b")
    jmp_to_stub = stub_va - (0x100025F0 + 5)
    data[0x25F0:0x25F5] = b"\xE9" + struct.pack("<i", jmp_to_stub)
    data[stub_off : stub_off + len(stub)] = stub

    dll_path.write_bytes(data)
    print(f"[OK] Patched bcrypt.dll (KDF_SECRET_APPEND, {len(stub)} bytes) -> {dll_path}")


def patch_kernelbase(dll_path: Path) -> None:
    data = bytearray(dll_path.read_bytes())
    pe_off, image_base, secs = parse_pe_sections(data)
    text_name, vsz, va, rsz, ra, sec_hdr = secs[0]
    if text_name != ".text" or va != 0x1000 or ra != 0x1000:
        raise RuntimeError(f"Unexpected kernelbase.dll layout: sec0={text_name}")

    exports = find_exports(
        data, {"QueryThreadCycleTime", "GetThreadTimes", "GetSystemTimeAsFileTime"}
    )
    if len(exports) != 3:
        raise RuntimeError(f"Could not resolve required exports in kernelbase.dll: {exports}")

    qtct_va = exports["QueryThreadCycleTime"]
    gtt_va = exports["GetThreadTimes"]
    gst_va = exports["GetSystemTimeAsFileTime"]
    qtct_rva = qtct_va - image_base

    # Place implementation in empty padding at end of .text
    stub_rva = (vsz + 0x1000 + 0xFF) & ~0xFF
    stub_va = image_base + stub_rva
    if stub_rva + 0x200 > rsz + 0x1000:
        raise RuntimeError("Insufficient padding at end of kernelbase.dll .text section")

    asm = rf"""
    .code32
    .globl _start
    _start:
        push %ebp
        mov  %esp, %ebp
        sub  $0x28, %esp

        mov  0xc(%ebp), %ecx
        test %ecx, %ecx
        jnz  1f
        mov  %fs:0x18, %eax
        movl $0x57, 0x34(%eax)
        xor  %eax, %eax
        leave
        ret  $0x8

    1:
        lea  -0x20(%ebp), %eax
        push %eax
        lea  -0x18(%ebp), %eax
        push %eax
        lea  -0x10(%ebp), %eax
        push %eax
        lea  -0x08(%ebp), %eax
        push %eax
        push 0x8(%ebp)
        .byte 0xe8
        .long {gtt_va} - ({stub_va} + (. - _start) + 4)
        test %eax, %eax
        jz   9f

        mov  -0x10(%ebp), %eax
        mov  -0x0c(%ebp), %edx
        mov  %eax, %ecx
        or   %edx, %ecx
        jnz  2f

        lea  -0x28(%ebp), %eax
        push %eax
        .byte 0xe8
        .long {gst_va} - ({stub_va} + (. - _start) + 4)
        mov  -0x28(%ebp), %eax
        mov  -0x24(%ebp), %edx

    2:
        sub  -0x08(%ebp), %eax
        sbb  -0x04(%ebp), %edx
        jae  3f
        xor  %eax, %eax
        xor  %edx, %edx
    3:
        shrd $8, %edx, %eax
        shr  $8, %edx

        push %ebx
        push %esi
        mov  -0x18(%ebp), %ebx
        mov  -0x14(%ebp), %esi
        add  -0x20(%ebp), %ebx
        adc  -0x1c(%ebp), %esi
        shld $8, %ebx, %esi
        shl  $8, %ebx

        add  %ebx, %eax
        adc  %esi, %edx
        pop  %esi
        pop  %ebx

        mov  %eax, %ecx
        or   %edx, %ecx
        jnz  4f
        inc  %eax
    4:
        mov  0xc(%ebp), %ecx
        mov  %eax, (%ecx)
        mov  %edx, 4(%ecx)
        mov  $1, %eax
    9:
        leave
        ret  $0x8
    """
    stub = assemble_x86_32(asm)
    if any(b != 0 for b in data[stub_rva : stub_rva + len(stub)]):
        raise RuntimeError(f"Code cave at RVA {stub_rva:#x} in kernelbase.dll is not empty")

    new_vsz = (stub_rva - va) + ((len(stub) + 0x1FF) & ~0x1FF)
    struct.pack_into("<I", data, sec_hdr + 8, max(vsz, new_vsz))
    struct.pack_into("<I", data, sec_hdr + 16, max(rsz, new_vsz))
    struct.pack_into("<I", data, pe_off + 24 + 64, 0)

    # Clear base relocations inside original QueryThreadCycleTime stub [qtct_rva .. qtct_rva + 0x80)
    rel_rva, rel_sz = struct.unpack_from("<II", data, pe_off + 0xA0)
    ro = rva_to_offset(rel_rva, secs)
    pos = 0
    cleared = 0
    while pos < rel_sz:
        page_rva, block_sz = struct.unpack_from("<II", data, ro + pos)
        if block_sz == 0:
            break
        for off in range(pos + 8, pos + block_sz, 2):
            entry = struct.unpack_from("<H", data, ro + off)[0]
            typ, rva = entry >> 12, page_rva + (entry & 0xFFF)
            if typ != 0 and qtct_rva <= rva < qtct_rva + 0x80:
                struct.pack_into("<H", data, ro + off, 0)
                cleared += 1
        pos += block_sz

    data[stub_rva : stub_rva + len(stub)] = stub
    jmp_disp = stub_va - (qtct_va + 2 + 5)
    entry_patch = b"\x8B\xFF\xE9" + struct.pack("<i", jmp_disp) + b"\x90" * (0x80 - 7)
    qtct_off = rva_to_offset(qtct_rva, secs)
    data[qtct_off : qtct_off + 0x80] = entry_patch

    dll_path.write_bytes(data)
    print(
        f"[OK] Patched kernelbase.dll (QueryThreadCycleTime, {len(stub)} bytes, "
        f"cleared {cleared} relocs) -> {dll_path}"
    )


def clone_and_patch_runner(runners_dir: Path, src_name: str, dst_name: str, bottle_dir: Path | None) -> None:
    src = runners_dir / src_name
    dst = runners_dir / dst_name
    if not src.is_dir():
        raise FileNotFoundError(f"Source runner not found: {src}")

    if dst.exists():
        shutil.rmtree(dst)

    # Hardlink-clone runner so original runner stays untouched and no disk space is wasted
    subprocess.check_call(["cp", "-al", str(src), str(dst)])

    for dll_name, patch_fn in [("bcrypt.dll", patch_bcrypt), ("kernelbase.dll", patch_kernelbase)]:
        orig_dll = src / "lib/wine/i386-windows" / dll_name
        dest_dll = dst / "lib/wine/i386-windows" / dll_name
        dest_dll.unlink()  # Break hardlink before modifying!
        shutil.copy2(orig_dll, dest_dll)
        patch_fn(dest_dll)

        if bottle_dir and (bottle_dir / "drive_c/windows/syswow64").is_dir():
            shutil.copy2(dest_dll, bottle_dir / "drive_c/windows/syswow64" / dll_name)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create patched soda-11.0-10-dejavu2 runner for Bottles.")
    parser.add_argument("--runners-dir", type=Path, default=DEFAULT_RUNNERS_DIR)
    parser.add_argument("--source-runner", default="soda-11.0-10")
    parser.add_argument("--target-runner", default="soda-11.0-10-dejavu2")
    parser.add_argument(
        "--bottle-dir",
        type=Path,
        default=Path.home() / ".var/app/com.usebottles.bottles/data/bottles/bottles/DejaVu2",
    )
    args = parser.parse_args()

    try:
        clone_and_patch_runner(args.runners_dir, args.source_runner, args.target_runner, args.bottle_dir)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
