"""A pool test target that takes as many seconds as its file says (320b); importable by name."""

import os
import time
from pathlib import Path

from ffcore.knowledge.convert.types import ConversionResult


def target(path: Path, deadline: float) -> ConversionResult:
    text = path.read_text()
    if text == "die":  # as the kernel's memory killer would
        os._exit(137)
    time.sleep(float(text))
    return ConversionResult(path.stem, "test")
