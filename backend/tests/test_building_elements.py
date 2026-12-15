import pytest
from fastapi import HTTPException

from api.models.query import BuildingElementDraft, BuildingElementMaterialDraft
from api.services.buildings import check_building_elements

# building owns element 10 with element material 100; 20 and 200 belong to another building
OWNED = {10: {100}}


def element(id=None, *mat_ids):
    mats = [BuildingElementMaterialDraft(id=m) for m in mat_ids]
    return BuildingElementDraft.model_construct(id=id, materials=mats)


def rejected(elements, owned=OWNED):
    with pytest.raises(HTTPException) as e:
        check_building_elements(elements, owned)
    return e.value.status_code == 400


def test_accepts_own_and_new():
    check_building_elements([element(10, 100, None), element(None, None)], OWNED)
    check_building_elements([element(None)], {})


def test_rejects_foreign_element():
    assert rejected([element(20)])
    assert rejected([element(10)], {})  # create: no element may be referenced


def test_rejects_foreign_material():
    assert rejected([element(10, 200)])
    assert rejected([element(None, 100)])  # new element cannot take an existing material
