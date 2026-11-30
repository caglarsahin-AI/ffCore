"""What a widget session may call (K-15-0001 karar 5): the bound agent's chat, nothing else.

The same run, stream, source, feedback, answer and approval routes as the 11 chat, inside the
channel's project and, for a new run, the channel's agent only. Every other route (lists,
settings, memory, the console, the facade) is 403 `widget_scope`. Roles and access modes still
come from 03/07 on top of this: the scope narrows, it never grants.

r1 MAJOR-1 (K-15-0009 A): the path alone is not enough. `match` names the resource a route acts
on (`run`, `conversation`, `approval`), and the resolver (channels/resolver.py) binds it to the
channel before the route runs: a widget run of the channel's agent by the session's own user.
"""

import re
from dataclasses import dataclass

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_KEY = r"[A-Za-z0-9_-]+"


@dataclass(frozen=True)
class Match:
    rule: str  # start_run | run | conversation | approval
    resource_id: str | None


def _rules(project_id: str) -> list[tuple[str, str, re.Pattern]]:
    p = rf"/api/v1/projects/{re.escape(project_id)}"
    run = rf"{p}/runs/(?P<id>{_UUID})"
    return [
        ("POST", "start_run", re.compile(rf"{p}/agents/(?P<agent>{_KEY})/runs")),
        ("GET", "run", re.compile(run)),
        ("GET", "run", re.compile(rf"{run}/(events|stream)")),
        ("GET", "run", re.compile(rf"{run}/sources/{_UUID}")),
        ("POST", "run", re.compile(rf"{run}/(resume|feedback|cancel)")),
        ("GET", "conversation", re.compile(rf"{p}/conversations/(?P<id>{_UUID})/messages")),
        ("POST", "approval", re.compile(rf"{p}/approvals/(?P<id>{_UUID})/(approve|reject)")),
    ]


def match(method: str, path: str, *, project_id: str, agent_key: str) -> Match | None:
    if ".." in path or "//" in path:
        return None
    for rule_method, rule, pattern in _rules(project_id):
        if method.upper() != rule_method:
            continue
        found = pattern.fullmatch(path)
        if found is None:
            continue
        groups = found.groupdict()
        if groups.get("agent") is not None and groups["agent"] != agent_key:
            return None
        return Match(rule=rule, resource_id=groups.get("id"))
    return None


def allowed(method: str, path: str, *, project_id: str, agent_key: str) -> bool:
    return match(method, path, project_id=project_id, agent_key=agent_key) is not None
