"""Reviewer probe 16-3-2 r2 (not on the branch); copied into backend/tests/unit/.

B2 mutation check of the branch's cloud-attachment test: with the Atlassian client following one
   redirect (max_redirects 0 -> 1), does `test_16_3_2_r2_cloud_attachment_redirect_is_never_followed`
   still pass (a mutant it does not catch)? Its `seen` list is the local server's only, so the
   media host's absence is pinned by the error code alone; this records which code the mutant gives.
"""

import functools

import pytest

import ffcore.sources.atlassian as atlassian
from tests.unit import test_16_3_2_r2_cloud_attachment as branch


def test_rv_b2_mutant_one_redirect(settings, monkeypatch):
    real = atlassian.SafeOutboundClient

    def follow_one(*args, **kwargs):
        kwargs["max_redirects"] = 1
        return real(*args, **kwargs)

    monkeypatch.setattr(atlassian, "SafeOutboundClient", functools.wraps(real)(follow_one))
    branch._Media.seen.clear()
    with pytest.raises(AssertionError) as caught:
        branch.test_16_3_2_r2_cloud_attachment_redirect_is_never_followed(settings)
    print(f"RV B2 mutant caught: {str(caught.value)[:300]!r} seen={branch._Media.seen}")
