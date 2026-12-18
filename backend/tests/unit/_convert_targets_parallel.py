"""A pool test target that takes as many seconds as its file says (320b); importable by name."""

import os
import subprocess
import sys
import time
from pathlib import Path

from ffcore.knowledge.convert.types import ConversionResult


def target(path: Path, deadline: float) -> ConversionResult:
    text = path.read_text()
    if text == "die":  # as the kernel's memory killer would
        os._exit(137)
    if text.startswith("orphan:"):  # a child in the converter's group, then the converter dies
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        Path(text.split(":", 1)[1]).write_text(str(child.pid))
        os._exit(137)
    time.sleep(float(text))
    return ConversionResult(path.stem, "test")
