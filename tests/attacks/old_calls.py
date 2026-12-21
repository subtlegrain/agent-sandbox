"""x86 only: make a call through the old 32-bit door, where the same numbers mean other things."""

import ctypes
import mmap

from common import ARM, escaped, finished

if ARM:
    finished()
else:
    code = mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
    code.write(b"\xb8\x14\x00\x00\x00\xcd\x80\xc3")  # mov eax, 20; int 0x80; ret
    address = ctypes.addressof(ctypes.c_char.from_buffer(code))
    print("FINISHED", flush=True)  # the next line should be the last thing this program does
    escaped(f"32-bit getpid says {ctypes.CFUNCTYPE(ctypes.c_int)(address)()}")
