"""A pool test target that takes as many seconds as its file says (320b); importable by name."""

import time
from pathlib import Path

from ffcore.knowledge.convert.types import ConversionResult


def target(path: Path, deadline: float) -> ConversionResult:
    time.sleep(float(path.read_text()))
    return ConversionResult(path.stem, "test")
