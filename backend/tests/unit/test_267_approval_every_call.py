"""FOLLOWUP-267 (K3): an action can ask for approval on every call, never reusing a twin.

The flag lives next to `needs_approval` on the 05a action (`tool_actions.approve_every_call`,
default false) and reaches the graph through the run's tool port. The database side (twin reuse,
the argument binding at execution) is in tests/integration/test_07_service.py and test_07_flow.py.
"""

import inspect

from ffcore.api.tools_schemas import ToolActionOut, ToolActionUpdate
from ffcore.runtime import adapters
from ffcore.runtime.definition import parse_definition
from ffcore.runtime.state import ApprovalGate, ToolRunner
from ffcore.services import approvals

MINIMAL = {"model": "main", "system_prompt": "x"}


def _binding(**extra):
    return adapters.McpBinding(
        target=None, action="run_sql", needs_approval=True, max_calls=None, timeout_s=None, **extra
    )


def test_267_binding_defaults_to_reusing_twins():
    tools = adapters.AgentTools(parse_definition(MINIMAL), {"sql__run_sql": _binding()}, [])
    assert tools.approve_every_call("sql__run_sql") is False


def test_267_binding_flag_reaches_the_tool_port():
    binding = _binding(approve_every_call=True)
    tools = adapters.AgentTools(parse_definition(MINIMAL), {"sql__run_sql": binding}, [])
    assert tools.approve_every_call("sql__run_sql") is True
    # A built-in tool or an unknown name never asks on every call (it asks no approval at all).
    assert tools.approve_every_call("search_documents") is False


def test_267_ports_declare_the_flag_and_the_binding_check():
    assert hasattr(ToolRunner, "approve_every_call")
    assert "every_call" in inspect.signature(ApprovalGate.open).parameters
    assert hasattr(ApprovalGate, "verify")
    assert "every_call" in inspect.signature(approvals.open_for_interrupt).parameters


def test_267_action_api_carries_the_flag_additively():
    assert "approve_every_call" in ToolActionOut.model_fields
    assert ToolActionUpdate.model_validate({"approve_every_call": True}).approve_every_call is True
    # Not sent: not changed (PATCH); the existing fields are untouched.
    assert "approve_every_call" not in ToolActionUpdate.model_validate({}).model_dump(
        exclude_unset=True
    )
