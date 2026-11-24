"""16-3-2 (K-16-0051): the test stack mounts the e2e fixture tree as its network folder.

`.env.test` points FS_SOURCES_HOST_DIR at a directory that exists, relative to the compose
project directory (the repo root, where Makefile and the gate run compose); the tree is small and
synthetic, with two folders for `folder:` groups and a file Kapı 0 skips."""

from pathlib import Path

from ffcore.knowledge import scope

REPO = Path(__file__).resolve().parents[3]


def _env_value(name: str) -> str:
    text = (REPO / ".env.test").read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln.startswith(f"{name}=")]
    assert len(lines) == 1, f".env.test must set {name} exactly once"
    return lines[0].split("=", 1)[1]


def test_16_3_2_test_stack_network_folder_is_the_e2e_fixture():
    value = _env_value("FS_SOURCES_HOST_DIR")
    assert value == "./frontend/tests/e2e/sources"
    root = REPO / value
    assert root.is_dir(), f"{root} is missing"
    files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    assert 0 < len(files) <= 10, files
    folders = {Path(f).parts[1] for f in files if len(Path(f).parts) > 2}
    assert {"politikalar", "destek"} <= folders
    skipped = [f for f in files if scope.gate0_upload(f, 1)[0] == "skipped"]
    assert skipped == ["ornek/destek/fiyat-tablosu.csv"]
