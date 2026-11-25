"""16-3-2 S1 (K-16-0040): the reported source groups for the ACL mapping screen."""

from tests.integration import sources_support
from tests.integration.sources_support import (
    create_fs_source,
    document_text,
    drain,
    sources_url,
    sync,
    write_tree,
)

src_world = sources_support.src_world


def groups(w, source_id, client="admin"):
    return w[client].get(sources_url(w, f"/{source_id}/acl-groups"))


def test_16_3_2_acl_groups_lists_every_reported_group_with_counts(src_world):
    w = src_world
    write_tree(
        w["root"],
        {
            "genel.md": document_text("Genel"),
            "sozlesmeler/a.md": document_text("A"),
            "sozlesmeler/yonetim/b.md": document_text("B"),
        },
    )
    # Manual: a synced daily source would be due in the other scheduler tests' ticks (shared DB).
    source = create_fs_source(w, schedule={"kind": "manual"})
    empty = groups(w, source["id"])
    assert empty.status_code == 200, empty.text
    assert empty.json() == {"data": [], "unmapped": 0, "wildcard": False}
    sync(w, source["id"])
    drain(w)
    listed = groups(w, source["id"]).json()
    assert listed["data"] == [
        {"external_group": "folder:/", "items": 3, "mapped": False},
        {"external_group": "folder:/sozlesmeler", "items": 2, "mapped": False},
        {"external_group": "folder:/sozlesmeler/yonetim", "items": 1, "mapped": False},
    ]
    assert listed["unmapped"] == 3 and listed["wildcard"] is False
    # A mapping (also one for a folder no item has yet, S2) marks the reported group mapped.
    put = w["admin"].put(
        sources_url(w, f"/{source['id']}/acl-mappings"),
        json={
            "mappings": [
                {"external_group": "folder:/sozlesmeler/yonetim", "role": "admin"},
                {"external_group": "folder:/arsiv", "role": "analyst"},
            ]
        },
    )
    assert put.status_code == 200, put.text
    listed = groups(w, source["id"]).json()
    assert [g["mapped"] for g in listed["data"]] == [False, False, True]
    assert listed["unmapped"] == 2
    # '*' is reported as a wildcard, never as a reported group.
    w["admin"].put(
        sources_url(w, f"/{source['id']}/acl-mappings"),
        json={"mappings": [{"external_group": "*", "role": "analyst"}]},
    )
    assert groups(w, source["id"]).json()["wildcard"] is True


def test_16_3_2_acl_groups_is_for_project_admins(src_world):
    w = src_world
    source = create_fs_source(w, schedule={"kind": "manual"})
    for client in ("developer", "analyst"):
        assert groups(w, source["id"], client).status_code == 403, client
    other = w["admin"].get(sources_url(w, "/00000000-0000-0000-0000-000000000000/acl-groups"))
    assert other.status_code == 404, other.text
