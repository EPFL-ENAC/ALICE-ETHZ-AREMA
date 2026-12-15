from datetime import UTC, datetime
from logging import debug

from enacit4r_sql.utils.query import QueryBuilder
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from sqlalchemy.sql import text
from sqlmodel import select

from api.auth import User
from api.db import AsyncSession
from api.models.domain import (
    Building,
    BuildingElement,
    BuildingElementMaterial,
    BuildingElementProfessional,
    BuildingMaterial,
    FileItem,
    Professional,
)
from api.models.query import (
    BuildingDraft,
    BuildingElementDraft,
    BuildingResult,
    GroupByCount,
    GroupByResult,
)
from api.services.building_elements import BuildingElementService
from api.services.entity import WORKFLOW_FIELDS, EntityService
from api.services.s3 import s3_client
from api.services.search import EntityIndexer, EntityIndexService
from api.utils.files import moveTempFile


def check_building_elements(elements: list[BuildingElementDraft], owned: dict[int, set[int]]) -> None:
    """Reject element or element material ids that the building does not own: saving them would overwrite or
    move rows of another building"""
    for element in elements or []:
        if element.id is not None and element.id not in owned:
            raise HTTPException(
                status_code=400, detail=f"Building element {element.id} does not belong to this building"
            )
        own_materials = owned.get(element.id, set())
        for mat in element.materials or []:
            if mat.id is not None and mat.id not in own_materials:
                raise HTTPException(
                    status_code=400,
                    detail=f"Building element material {mat.id} does not belong to this building element",
                )


class BuildingQueryBuilder(QueryBuilder):
    def build_count_query_with_joins(self, filter):
        query = self.build_count_query()
        query = self._apply_joins(query, filter)
        return query

    def build_group_query_with_joins(self, filter, group_by_column):
        query = self._apply_filter(select(group_by_column, func.count(func.distinct(self.model.id))))
        query = self._apply_joins(query, filter)
        return query.group_by(group_by_column)

    def build_query_with_joins(self, total_count, filter, fields=None):
        start, end, query = self.build_query(total_count, fields)
        query = self._apply_joins(query, filter)
        if fields is None or len(fields) == 0:
            query = query.options(
                selectinload(Building.building_materials),
                selectinload(Building.building_elements),
                selectinload(Building.professionals),
            )
        return start, end, query

    def _apply_joins(self, query, filter):
        query = query.distinct()
        return query


class BuildingIndexService(EntityIndexService):
    def __init__(self, session: AsyncSession):
        super().__init__()
        self.session = session

    async def dumpModel(self, entity: Building) -> dict:
        doc = await super().dumpModel(entity)
        if hasattr(entity, "building_elements"):
            doc["building_elements"] = []
            for be in entity.building_elements:
                be_doc = be.model_dump()
                # get professionals for this building element
                professionals = await self.session.exec(
                    select(BuildingElementProfessional).where(BuildingElementProfessional.building_element_id == be.id)
                )
                be_doc["professionals"] = [bpro.model_dump() for bpro in professionals]
                # get materials for this building element
                materials = await self.session.exec(
                    select(BuildingElementMaterial).where(BuildingElementMaterial.building_element_id == be.id)
                )
                be_doc["materials"] = [bem.model_dump() for bem in materials]
                doc["building_elements"].append(be_doc)
        return doc


class BuildingService(EntityService):
    def __init__(self, session: AsyncSession):
        super().__init__(session, "building")

    async def reIndexAll(self) -> int:
        """Index all buildings that were published"""
        indexService = self._make_indexer()
        # delete documents of this type
        indexService.deleteEntities(self.entityType)
        # add all documents
        count = 0
        query = select(Building).options(
            selectinload(Building.building_materials),
            selectinload(Building.building_elements),
            selectinload(Building.professionals),
        )
        for entity in (await self.session.exec(query)).all():
            if entity.published_at is not None or entity.state == "to-publish":
                await indexService.addEntity(
                    self.entityType, entity, self._makeTags(entity), await self._makeRelations(entity)
                )
                count += 1
                entity.published_at = datetime.now(UTC)
                if entity.state == "to-publish":
                    entity.state = "draft"
                    entity.assigned_to = None
                    entity.assigned_at = None
        await self.session.commit()
        debug(f"Published {count} buildings")
        return count

    async def count(self) -> int:
        """Count all buildings"""
        count = (await self.session.exec(text("select count(id) from Building"))).scalar()
        return count

    async def count_group_by(self, filter: dict, group_by: str) -> dict:
        """Count all buildings matching filter"""
        builder = BuildingQueryBuilder(
            Building,
            filter,
            [],
            [],
            {
                "$building_materials": BuildingMaterial,
                "$building_elements": BuildingElement,
                "$professionals": Professional,
            },
        )

        # Do a query to satisfy total count
        count_query = builder.build_group_query_with_joins(filter, getattr(Building, group_by))
        group_by_count_res = await self.session.exec(count_query)
        group_by_counts = group_by_count_res.all()

        # Convert to dict
        return GroupByResult(
            field=group_by,
            counts=[GroupByCount(value=str(item[0]) if item[0] else None, count=item[1]) for item in group_by_counts],
        )

    async def get(self, id: int, with_relations: bool = False) -> Building:
        """Get a building by id"""
        query = select(Building).where(Building.id == id)
        if with_relations:
            query = query.options(
                selectinload(Building.building_materials),
                selectinload(Building.building_elements),
                selectinload(Building.professionals),
            )
        res = await self.session.exec(query)
        entity = res.one_or_none()
        if not entity:
            raise HTTPException(status_code=404, detail="Building not found")
        return entity

    async def delete(self, id: int) -> Building:
        """Delete a building by id"""
        res = await self.session.exec(
            select(Building)
            .where(Building.id == id)
            .options(
                selectinload(Building.building_materials),
                selectinload(Building.building_elements),
                selectinload(Building.professionals),
            )
        )
        entity = res.one_or_none()
        if not entity:
            raise HTTPException(status_code=404, detail="Building not found")
        await s3_client.delete_files(f"{self.folder}/{entity.id}")
        entity.building_materials.clear()
        entity.building_elements.clear()
        entity.professionals.clear()
        await self.session.delete(entity)
        await self.session.commit()
        # delete from index
        self._make_indexer().deleteEntity(self.entityType, entity.id)
        return entity

    async def find(self, filter: dict, fields: list, sort: list, range: list) -> BuildingResult:
        """Get all buildings matching filter and range"""
        builder = BuildingQueryBuilder(
            Building,
            filter,
            sort,
            range,
            {
                "$building_materials": BuildingMaterial,
                "$building_elements": BuildingElement,
                "$professionals": Professional,
            },
        )

        # Do a query to satisfy total count
        count_query = builder.build_count_query_with_joins(filter)
        total_count_query = await self.session.exec(count_query)
        total_count = total_count_query.one()

        # Main query
        start, end, query = builder.build_query_with_joins(total_count, filter, fields)

        # Execute query
        results = await self.session.exec(query)
        entities = results.all()

        return BuildingResult(total=total_count, skip=start, limit=end - start + 1, data=entities)

    async def find_by_source(self, source: str) -> Building | None:
        """Find a building by its source"""
        query = select(Building).where(Building.source == source)
        res = await self.session.exec(query)
        return res.first()

    async def find_by_source_prefix(self, source_prefix: str) -> list[Building]:
        """Find buildings by source prefix"""
        query = select(Building).where(Building.source.startswith(source_prefix))
        res = await self.session.exec(query)
        return res.all()

    async def create(self, payload: BuildingDraft, user: User = None) -> Building:
        """Create a new building"""
        self.check_files(payload.files)
        check_building_elements(payload.building_elements, {})
        entity = Building()
        for key, value in payload.model_dump(exclude=WORKFLOW_FIELDS).items():
            if key not in [
                "id",
                "created_at",
                "updated_at",
                "created_by",
                "updated_by",
                "published_at",
                "published_by",
                "building_material_ids",
                "building_elements",
                "professional_ids",
            ]:
                setattr(entity, key, value)
        entity.created_at = datetime.now(UTC)
        entity.updated_at = datetime.now(UTC)
        if user:
            entity.created_by = user.username
            entity.updated_by = user.username
        # handle relationships
        new_bms = await self._get_building_materials(payload.building_material_ids)
        entity.building_materials.clear()
        entity.building_materials.extend(new_bms)
        new_pros = await self._get_professionals(payload.professional_ids)
        entity.professionals.clear()
        entity.professionals.extend(new_pros)
        self.session.add(entity)
        await self.session.commit()

        # handle tmp files
        if entity.files:
            s3_folder = f"{self.folder}/{entity.id}"
            new_files = []
            for i, item_dict in enumerate(entity.files):
                if "ref" in item_dict:
                    item = await moveTempFile(FileItem(**item_dict), i, s3_folder)
                    new_files.append(item.model_dump())
                elif "url" in item_dict:
                    new_files.append(item_dict)
            entity.files = new_files
            await self.session.commit()
        # handle building elements
        await self._apply_building_elements(entity.id, payload.building_elements)
        return entity

    async def update(self, id: int, payload: BuildingDraft, user: User = None) -> Building:
        """Update a building"""
        self.check_files(payload.files, id)
        res = await self.session.exec(
            select(Building)
            .where(Building.id == id)
            .options(
                selectinload(Building.building_materials),
                selectinload(Building.building_elements),
                selectinload(Building.professionals),
            )
        )
        entity = res.one_or_none()
        if not entity:
            raise HTTPException(status_code=404, detail="Building not found")
        # check edit permission
        if not self.can_edit(entity, user):
            raise HTTPException(status_code=403, detail="Not enough permissions")
        # before any commit, so a rejected payload changes nothing
        check_building_elements(payload.building_elements, await self._owned_elements(id))
        for key, value in payload.model_dump(exclude=WORKFLOW_FIELDS).items():
            if key not in [
                "id",
                "created_at",
                "updated_at",
                "created_by",
                "updated_by",
                "published_at",
                "published_by",
                "building_material_ids",
                "building_elements",
                "professional_ids",
            ]:
                setattr(entity, key, value)
        entity.updated_at = datetime.now(UTC)
        entity.updated_by = user.username
        # handle tmp files
        if entity.files:
            s3_folder = f"{self.folder}/{entity.id}"
            new_files = []
            for i, item_dict in enumerate(entity.files):
                if "ref" in item_dict:
                    item = await moveTempFile(FileItem(**item_dict), i, s3_folder)
                    new_files.append(item.model_dump())
                elif "url" in item_dict:
                    new_files.append(item_dict)
            entity.files = new_files
        # handle relationships
        new_bms = await self._get_building_materials(payload.building_material_ids)
        entity.building_materials.clear()
        entity.building_materials.extend(new_bms)
        new_pros = await self._get_professionals(payload.professional_ids)
        entity.professionals.clear()
        entity.professionals.extend(new_pros)
        await self.session.commit()
        # handle building elements
        await self._apply_building_elements(entity.id, payload.building_elements)
        return entity

    async def set_state(self, id: int, state: str, user: User = None) -> None:
        """Set the state of a building by id"""
        entity = await self.get(id)
        entity = await self.apply_state(entity, state, user)
        await self.session.commit()

    async def set_assignee(self, id: int, assignee: str | None, user: User = None) -> None:
        """Set the assignee of a building by id"""
        entity = await self.get(id)
        await self.assign(entity, assignee, user)

    async def index(self, id: int, user: User = None) -> None:
        """Publish a building by id"""
        entity = await self.get(id, with_relations=True)
        await self._make_indexer().updateEntity(
            self.entityType, entity, self._makeTags(entity), await self._makeRelations(entity)
        )
        entity.published_at = datetime.now(UTC)
        if user:
            entity.published_by = user.username
        entity.state = "draft"
        entity.assigned_to = None
        entity.assigned_at = None
        await self.session.commit()

    async def remove_index(self, id: int, user: User = None) -> None:
        """Unpublish a building by id"""
        entity = await self.get(id)
        self._make_indexer().deleteEntity(self.entityType, entity.id)
        entity.published_at = None
        entity.published_by = None
        entity.state = "draft"
        entity.assigned_to = None
        entity.assigned_at = None
        await self.session.commit()

    async def _apply_building_elements(self, building_id: int, elements: list[BuildingElementDraft]):
        be_service = BuildingElementService(self.session)
        # look up building elements for this building
        res = await be_service.find({"building_id": building_id}, [], [], [])
        bes = res.data
        updated_ids = [be.id for be in elements if be.id is not None]
        # delete building elements that are not in the new list
        for be in bes:
            if be.id not in updated_ids:
                await be_service.delete(be.id)
        # create/update building elements
        for element in elements:
            element.building_id = building_id
            if element.id is None:
                await be_service.create(element)
            else:
                await be_service.update(element.id, element)

    async def _owned_elements(self, building_id: int) -> dict[int, set[int]]:
        """Map each element id of the building to its element material ids"""
        rows = await self.session.exec(
            select(BuildingElement.id, BuildingElementMaterial.id)
            .outerjoin(BuildingElementMaterial, BuildingElementMaterial.building_element_id == BuildingElement.id)
            .where(BuildingElement.building_id == building_id)
        )
        owned = {}
        for be_id, bem_id in rows.all():
            owned.setdefault(be_id, set())
            if bem_id is not None:
                owned[be_id].add(bem_id)
        return owned

    def _makeTags(self, entity: Building) -> list[str]:
        tags = []
        if entity.type:
            tags.append(entity.type)
        if entity.status:
            tags.append(entity.status)
        if entity.materials:
            tags.extend(entity.materials)
        return tags

    async def _makeRelations(self, entity: Building) -> list[str]:
        # building materials
        relates_to = [f"building-material:{bm.id}" for bm in entity.building_materials]
        # professionals
        relates_to.extend([f"professional:{pro.id}" for pro in entity.professionals])
        # building elements
        relates_to.extend([f"technical-construction:{be.technical_construction_id}" for be in entity.building_elements])
        be_ids = [be.id for be in entity.building_elements]
        # building elelement professionals
        for be_id in be_ids:
            relations = (
                await self.session.exec(
                    select(BuildingElementProfessional).where(BuildingElementProfessional.building_element_id == be_id)
                )
            ).all()
            for rel in relations:
                pid = f"professional:{rel.professional_id}"
                if pid not in relates_to:
                    relates_to.append(pid)
        for be_id in be_ids:
            relations = (
                await self.session.exec(
                    select(BuildingElementMaterial).where(BuildingElementMaterial.building_element_id == be_id)
                )
            ).all()
            for rel in relations:
                bmid = f"building-material:{rel.building_material_id}"
                if bmid not in relates_to:
                    relates_to.append(bmid)

        return relates_to

    async def _get_building_materials(self, ids: list[int]):
        return await self.session.exec(select(BuildingMaterial).filter(BuildingMaterial.id.in_(ids)))

    async def _get_building_elements(self, ids: list[int]):
        return await self.session.exec(
            select(BuildingElement)
            .filter(BuildingElement.id.in_(ids))
            .options(selectinload(BuildingElement.professionals), selectinload(BuildingElement.technical_construction))
        )

    async def _get_professionals(self, ids: list[int]):
        return await self.session.exec(select(Professional).filter(Professional.id.in_(ids)))

    def _make_indexer(self):
        return EntityIndexer(entity_index_service=BuildingIndexService(self.session))
