"""What a widget session may call (K-15-0001 karar 5): the bound agent's chat, nothing else.

The same run, stream, source, feedback, answer and approval routes as the 11 chat, inside the
channel's project and, for a new run, the channel's agent only. Every other route (lists,
settings, memory, the console, the facade) is 403 `widget_scope`. Roles and access modes still
come from 03/07 on top of this: the scope narrows, it never grants.
"""

import re

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_KEY = r"[A-Za-z0-9_-]+"


def _rules(project_id: str) -> list[tuple[str, re.Pattern]]:
    p = rf"/api/v1/projects/{re.escape(project_id)}"
    run = rf"{p}/runs/{_UUID}"
    return [
        ("POST", re.compile(rf"{p}/agents/(?P<agent>{_KEY})/runs")),
        ("GET", re.compile(run)),
        ("GET", re.compile(rf"{run}/(events|stream)")),
        ("GET", re.compile(rf"{run}/sources/{_UUID}")),
        ("POST", re.compile(rf"{run}/(resume|feedback|cancel)")),
        ("GET", re.compile(rf"{p}/conversations/{_UUID}/messages")),
        ("POST", re.compile(rf"{p}/approvals/{_UUID}/(approve|reject)")),
    ]


def allowed(method: str, path: str, *, project_id: str, agent_key: str) -> bool:
    if ".." in path or "//" in path:
        return False
    for rule_method, pattern in _rules(project_id):
        if method.upper() != rule_method:
            continue
        match = pattern.fullmatch(path)
        if match is None:
            continue
        agent = match.groupdict().get("agent")
        return agent is None or agent == agent_key
    return False
