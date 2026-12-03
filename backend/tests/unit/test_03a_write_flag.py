"""03a acceptance 3: every mutation route has a write=True role dependency, or CI fails."""

from fastapi import APIRouter, Depends, FastAPI
from fastapi.routing import APIRoute

from ffcore.core.auth import RoleRequirement, require_role
from ffcore.main import app

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
# Own-data endpoints that stay open in read-only access mode (brief 03 "salt-okunur modun
# istisnaları"): signing in and out, changing one's own password.
WRITE_EXEMPT = {"login", "logout", "change_password"}
# 17-2: the OIDC callback is signing in (no session yet), like login.
WRITE_EXEMPT |= {"oidc_callback"}
# 15: the widget's token exchange is signing in (an intranet token, no session yet), like login.
WRITE_EXEMPT |= {"exchange"}
# 15-2: a pressed Mattermost button comes from the Mattermost server, not a session: the signed
# button and 07's decide (role and access=edit of the verified channel user) are its gate.
WRITE_EXEMPT |= {"mattermost_action"}
# 15-3: a Teams activity comes from Bot Framework (its JWT is the credential), not a session;
# a card's submit is decided like a Mattermost button (07 role and access=edit of the presser).
WRITE_EXEMPT |= {"teams_messages"}
# 08: the guardrail test panel is a POST dry run (nothing stored, open in read-only mode),
# and the service-account-only internal evaluation endpoint (no user role applies there).
WRITE_EXEMPT |= {"test_guardrails", "evaluate_guardrails"}
# 08 tam 1b: the workers' NER (service account, reads text, writes nothing).
WRITE_EXEMPT |= {"internal_ner"}
# 04a: reads that are POST because the query travels in the body (open in read-only mode), and
# the service-account-only internal embedding endpoint (no user role applies there).
WRITE_EXEMPT |= {"search_knowledge_base", "test_query", "internal_embed"}
# 05a: the SQL tool context is a read that is POST because the question travels in the body,
# and the service-account-only token verification (review r1 MAJOR-1; no user role applies).
WRITE_EXEMPT |= {"sql_context", "verify_obo"}
# 06a: starting a run and answering its question are chat (read-only exception, like 11), and
# cancelling one's own run is own data; resume with an approval decision checks the agent's
# `approval.assign_to` role with edit access in the handler, because the body decides the rule
# (test_06a_3 covers the 403).
WRITE_EXEMPT |= {"create_run", "resume_run", "cancel_run"}
# fix/07-followups (FOLLOWUP-111): the approval sweep test hook, service account only and off
# unless FFCORE_TEST_HOOKS=1 (no user role applies there).
WRITE_EXEMPT |= {"sweep_approvals"}
# 06b: the facade's chat completion is an API key's call (no console role applies; a run it starts
# is audited as create_run is), and the service-account-only search of a key's run.
WRITE_EXEMPT |= {"chat_completions", "internal_key_search"}
# 11-1: deleting one's own conversation is own data, open in read-only mode (brief 11: read-only
# users chat and delete their own conversations); the handler finds the caller's rows only.
WRITE_EXEMPT |= {"delete_conversation"}
# 14 (K-14-0003): a member's own memory is their data and stays under their control in
# read-only mode too (remember, edit, delete, delete all, opt out and back in; the handlers
# touch the caller's rows only), and the worker's internal memory routes (service account).
WRITE_EXEMPT |= {
    "remember",
    "update_memory",
    "delete_memory",
    "delete_all_memories",
    "opt_out",
    "opt_in",
    "internal_recall",
    "internal_related",
    "internal_candidates",
}


def api_routes(routes):
    """Every APIRoute, also inside included routers (FastAPI 0.162 keeps them nested)."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from api_routes(route.original_router.routes)


def _requirements(dependant):
    for dep in dependant.dependencies:
        if isinstance(dep.call, RoleRequirement):
            yield dep.call
        yield from _requirements(dep)


def unmarked_mutations(application: FastAPI) -> list[str]:
    missing = []
    for route in api_routes(application.routes):
        if not (route.methods & MUTATING) or route.name in WRITE_EXEMPT:
            continue
        if not any(req.write for req in _requirements(route.dependant)):
            missing.append(f"{sorted(route.methods)} {route.path}")
    return missing


def test_03a_3_every_mutation_requires_write():
    assert unmarked_mutations(app) == []


def test_03a_3_scan_sees_every_mutation():
    # Guards against a vacuous pass: the walk must reach the nested /api/v1 routers.
    mutations = [r for r in api_routes(app.routes) if r.methods & MUTATING]
    assert len(mutations) >= 15


def test_03a_3_exemptions_are_real_routes():
    names = {route.name for route in api_routes(app.routes)}
    assert names >= WRITE_EXEMPT


def test_03a_3_scan_catches_an_unmarked_mutation():
    probe = FastAPI()
    router = APIRouter()

    @router.post("/marked")
    async def marked(actor=Depends(require_role("admin", write=True))):  # noqa: B008
        return {}

    @router.post("/read-only-dependency")
    async def read_only(actor=Depends(require_role("admin"))):  # noqa: B008
        return {}

    @router.delete("/bare")
    async def bare():
        return {}

    probe.include_router(router)
    assert unmarked_mutations(probe) == ["['POST'] /read-only-dependency", "['DELETE'] /bare"]
