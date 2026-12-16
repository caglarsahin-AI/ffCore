"""Worker targets for 04-9: what a file does is its name; a run of a file is a line in `log`."""

import os
import time
from pathlib import Path

from ffcore.knowledge.convert.types import ConversionResult, failed

HELD: list = []


def target(path: Path, deadline: float) -> ConversionResult:
    with open(path.parent / "log", "a") as log:
        log.write(f"{path.name} {os.getpid()}\n")
    name = path.name
    if name.startswith("fills"):  # leaves address space taken, as a converter library does
        import mmap

        HELD.append(mmap.mmap(-1, 1800 * 1024 * 1024))
    if name.startswith("brim"):  # nearly all of the address space, but the file converts
        import mmap
        import resource

        pages = int(Path("/proc/self/statm").read_text().split()[0])
        free = resource.getrlimit(resource.RLIMIT_AS)[0] - pages * resource.getpagesize()
        HELD.append(mmap.mmap(-1, free - 64 * 1024 * 1024))
    if name.startswith("needs"):
        return ConversionResult("x" * (len(bytearray(400 * 1024 * 1024)) // 2**23), "test")
    if name.startswith("caught"):  # a converter that turns the memory error into its own code
        try:
            bytearray(400 * 1024 * 1024)
        except MemoryError:
            return failed("docling", "docling_failed", "bad alloc")
    if name.startswith("hog"):
        bytearray(8 * 1024 * 1024 * 1024)
    if name.startswith("dies"):
        os._exit(11)
    if name.startswith("broken"):
        raise ValueError("broken file")
    if name.startswith("slow"):
        time.sleep(3)
    if "tired" in name:  # dies only in a process that has worked before
        if len((path.parent / "log").read_text().split(str(os.getpid()))) > 2:
            os._exit(9)
    return ConversionResult(name, "test")
