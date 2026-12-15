from types import SimpleNamespace

from api.models.domain import Building
from api.services.buildings import BuildingService


def user(role, name="contrib", id="u1"):
    return SimpleNamespace(id=id, username=name, client_roles=[role])


ADMIN = user("app-administrator", "admin", "a1")
REVIEWER = user("app-reviewer", "rev", "r1")
CREATOR = user("app-contributor")
CO_AUTHOR = user("app-contributor", "other", "u2")
STRANGER = user("app-contributor", "stranger", "u3")


def can_edit(state, who):
    entity = Building(name="b", type="house", state=state, created_by="contrib", authors=["user:u2"])
    return BuildingService(session=None).can_edit(entity, who)


def test_draft_editable_by_authors_and_staff():
    assert all(can_edit("draft", who) for who in [ADMIN, REVIEWER, CREATOR, CO_AUTHOR])
    assert not can_edit("draft", STRANGER)
    assert not can_edit("draft", None)


def test_in_review_only_staff():
    for state in ["in-review", "to-publish"]:
        assert can_edit(state, ADMIN) and can_edit(state, REVIEWER)
        assert not can_edit(state, CREATOR) and not can_edit(state, CO_AUTHOR)


def test_frozen_states_block_everyone():
    for state in ["locked", "to-delete", "to-unpublish"]:
        assert not any(can_edit(state, who) for who in [ADMIN, REVIEWER, CREATOR, CO_AUTHOR])


def test_no_state_is_draft():
    assert can_edit(None, CREATOR) and can_edit(None, CO_AUTHOR)
    assert not can_edit(None, STRANGER)
