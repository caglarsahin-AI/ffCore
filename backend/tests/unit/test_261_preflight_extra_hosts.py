"""FOLLOWUP-261: the M3 preflight accepts named extra internal hosts (16-2 Atlassian Data Center).

The fixed list stays the contract; a wider ALLOWED_INTERNAL_HOSTS passes only with the exact
extra names given on the command line (`--extra-internal-hosts`), never a CIDR or a wildcard,
and the output says how many were added (a count, no host name: the script prints no value).
"""

import yaml

from tests.unit.test_19_preflight import REPO, SAFE, _write, pf

BASE = "litellm,langfuse-web,mcp-search,mcp-sql,ffcore-qdrant,ollama"
EXTRA = ["confluence.corp.test", "jira.corp.test"]


def _verdict(tmp_path, env, stack="paycore", extra=None):
    verdicts = pf.check(pf.read_env(_write(tmp_path, env)), stack, extra_hosts=extra)
    return {k: (ok, why) for k, ok, why in verdicts}["ALLOWED_INTERNAL_HOSTS"]


def test_261_named_extra_hosts_widen_the_fixed_list(tmp_path):
    env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE + "," + ",".join(EXTRA)}
    assert _verdict(tmp_path, env) == (False, "not the M3 value")
    assert _verdict(tmp_path, env, extra=EXTRA) == (True, "2 extra hosts named")


def test_261_extra_hosts_must_all_be_present(tmp_path):
    env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE + ",confluence.corp.test"}
    assert _verdict(tmp_path, env, extra=EXTRA) == (False, "not the M3 value")


def test_261_extra_hosts_with_absent_setting_fail_loud(tmp_path):
    assert _verdict(tmp_path, SAFE, extra=EXTRA) == (
        False,
        "extra hosts named, ALLOWED_INTERNAL_HOSTS absent",
    )


def test_261_extra_hosts_are_exact_names(tmp_path):
    # A DNS name with at least one dot, RFC 1123 labels; never an address, a range or a wildcard.
    for bad in (
        "10.0.0.0/8",
        "*.corp.test",
        "",
        "169.254.169.254",
        "10.0.0.5",
        "::1",
        "corp",
        "-confluence.corp.test",
        "confluence..corp.test",
        "confluence_x.corp.test",
    ):
        env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE + "," + bad}
        assert _verdict(tmp_path, env, extra=[bad]) == (
            False,
            "extra host not an exact name",
        ), bad


def test_261_extra_hosts_are_not_stack_services(tmp_path):
    # Exempting the stack's own data stores would open them to any tool that takes a URL.
    for bad in ("postgres", "redis", "qdrant", "langfuse-postgres", "Redis"):
        env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE + "," + bad}
        assert _verdict(tmp_path, env, extra=[bad]) == (False, "extra host is a stack service"), bad


def test_261_stack_services_match_the_compose_file():
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text(encoding="utf-8"))
    assert pf.STACK_SERVICES == frozenset(compose["services"])


def test_261_fixed_list_name_is_not_an_extra_host(tmp_path):
    # A name already in the M3 list is refused, not counted as an extra host.
    env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE}
    assert _verdict(tmp_path, env, extra=["litellm"]) == (
        False,
        "extra host already in the M3 list",
    )
    assert _verdict(tmp_path, env, extra=["ffcore-qdrant"]) == (
        False,
        "extra host already in the M3 list",
    )


def test_261_count_is_singular_for_one_host(tmp_path):
    env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE + ",confluence.corp.test"}
    assert _verdict(tmp_path, env, extra=["confluence.corp.test"]) == (
        True,
        "1 extra host named",
    )


def test_261_cli_flag_and_no_host_name_printed(tmp_path, capsys):
    env = SAFE | {"ALLOWED_INTERNAL_HOSTS": BASE + "," + ",".join(EXTRA)}
    path = str(_write(tmp_path, env))
    args = ["--env-file", path, "--stack", "paycore", "--extra-internal-hosts", ",".join(EXTRA)]
    pf.main(args)
    out = capsys.readouterr().out
    assert "OK ALLOWED_INTERNAL_HOSTS (2 extra hosts named)" in out
    assert not any(host in out for host in EXTRA)
