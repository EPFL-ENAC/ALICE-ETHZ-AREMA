import asyncio
from types import SimpleNamespace

from api.models.domain import Building
from api.models.query import BuildingDraft, BuildingMaterialDraft
from api.services.building_materials import BuildingMaterialService
from api.services.buildings import BuildingService

# what a contributor might try to slip into a save payload
WORKFLOW = {
    "state": "locked",
    "assigned_to": "someone",
    "published_by": "someone",
}
CONTRIBUTOR = SimpleNamespace(id="u1", username="contrib", client_roles=["app-contributor"])


class FakeResult(list):
    def __init__(self, entity=None):
        super().__init__()
        self.entity = entity

    def one_or_none(self):
        return self.entity


class FakeSession:
    def __init__(self, entity=None):
        self.entity = entity

    async def exec(self, query):
        return FakeResult(self.entity)

    def add(self, entity):
        pass

    async def commit(self):
        pass


async def no_elements(*args):
    pass


def assert_workflow_untouched(entity, state="draft"):
    assert entity.state == state
    assert entity.assigned_to is None
    assert entity.published_by is None


def test_building_update_ignores_workflow_fields():
    stored = Building(id=1, name="old", type="house", state="draft", created_by="contrib")
    service = BuildingService(FakeSession(stored))
    service._apply_building_elements = no_elements
    service._owned_elements = no_elements
    payload = BuildingDraft(name="new", type="house", **WORKFLOW)
    entity = asyncio.run(service.update(1, payload, CONTRIBUTOR))
    assert entity.name == "new"
    assert_workflow_untouched(entity)


def test_building_create_ignores_workflow_fields():
    service = BuildingService(FakeSession())
    service._apply_building_elements = no_elements
    entity = asyncio.run(service.create(BuildingDraft(name="new", type="house", **WORKFLOW), CONTRIBUTOR))
    assert entity.name == "new"
    assert_workflow_untouched(entity)


def test_material_create_ignores_workflow_fields():
    service = BuildingMaterialService(FakeSession())
    payload = BuildingMaterialDraft(name="new", type="earth", **WORKFLOW)
    entity = asyncio.run(service.create(payload, CONTRIBUTOR))
    assert entity.name == "new"
    assert_workflow_untouched(entity)
