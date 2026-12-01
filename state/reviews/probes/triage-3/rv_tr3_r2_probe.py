"""Reviewer probe triage-3 r2 (stackless): TRUSTED_PROXIES /0 refusal and equivalent spellings.

Run inside backend/ (tools image, --network none). One line per input.
"""

from ffcore.core.config import Settings
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A


def mk(raw):
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        trusted_proxies=raw,
        **SETTINGS_03A,
    )


for raw in [
    "",
    "172.18.0.9",
    "172.18.0.9,10.0.1.0/24",
    "fd00::/8",
    "172.18.0.9/32",
    "0.0.0.0/0",
    "::/0",
    "0.0.0.0/0.0.0.0",
    "::0/0",
    "0:0:0:0:0:0:0:0/0",
    " ::/0 ",
    "10.0.0.5, 0.0.0.0/0",
    "0/0",
    "1.2.3.4/0",
    "0.0.0.0",
    "::",
    "0.0.0.0/1,128.0.0.0/1",
    "::ffff:0:0/96",
    "10.0.0.0/8",
]:
    try:
        print(f"V {raw!r} -> {mk(raw).trusted_proxies}")
    except Exception as e:  # noqa: BLE001
        lines = [ln for ln in str(e).splitlines() if "TRUSTED_PROXIES" in ln]
        print(f"V {raw!r} -> REFUSED {lines[0].strip()[:140] if lines else type(e).__name__}")
