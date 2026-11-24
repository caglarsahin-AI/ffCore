"""16-3-2 (K-16-0055): an empty include list of a network folder is refused, never a silent run
that lists no file. Left out, the include list is every file (`*`)."""

import pytest
from pydantic import ValidationError

from ffcore.sources.base import SourceError, SourceSpec
from ffcore.sources.fs import FsConfig, FsDriver


@pytest.mark.parametrize("globs", [[], [" ", ""]])
def test_16_3_2_empty_include_list_is_invalid(globs):
    with pytest.raises(ValidationError, match="include_globs"):
        FsConfig(root="paylasim", include_globs=globs)


def test_16_3_2_include_list_left_out_is_every_file():
    assert FsConfig(root="paylasim").include_globs == ["*"]
    assert FsConfig(root="paylasim", exclude_globs=[]).exclude_globs == []


def test_16_3_2_stored_empty_include_list_fails_the_driver_with_config_invalid(settings, tmp_path):
    # A source saved before the check: the driver refuses it with a code the run records.
    settings = settings.model_copy(update={"fs_sources_base": str(tmp_path)})
    spec = SourceSpec(
        id="s", kind="fs", deployment=None, config={"root": "paylasim", "include_globs": []}
    )
    with pytest.raises(SourceError) as caught:
        FsDriver(spec, None, None, settings)
    assert caught.value.code == "config_invalid"
    assert "include_globs" in caught.value.detail
