import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import api.services.buildings as buildings
from api.models.query import BuildingElementDraft


class FakeElementService:
    """Building 1 owns element 10; element 20 belongs to another building."""

    calls: list = []

    def __init__(self, session):
        pass

    async def find(self, filter, *args):
        assert filter == {"building_id": 1}
        return SimpleNamespace(data=[SimpleNamespace(id=10)])

    async def update(self, id, element):
        self.calls.append(("update", id))

    async def create(self, element):
        self.calls.append(("create", None))

    async def delete(self, id):
        self.calls.append(("delete", id))


def apply(monkeypatch, elements):
    FakeElementService.calls = []
    monkeypatch.setattr(buildings, "BuildingElementService", FakeElementService)
    service = buildings.BuildingService(session=None)
    asyncio.run(service._apply_building_elements(1, elements))
    return FakeElementService.calls


def element(id=None):
    return BuildingElementDraft.model_construct(id=id, building_id=None)


def test_updates_own_element(monkeypatch):
    assert apply(monkeypatch, [element(10), element()]) == [("update", 10), ("create", None)]


def test_rejects_foreign_element_before_any_change(monkeypatch):
    with pytest.raises(HTTPException) as e:
        apply(monkeypatch, [element(20)])
    assert e.value.status_code == 400
    assert FakeElementService.calls == []
