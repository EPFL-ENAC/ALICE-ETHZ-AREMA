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
    BuildingBuildingMaterial,
    BuildingMaterial,
    BuildingMaterialNaturalResource,
    FileItem,
    NaturalResource,
    ProfessionalBuildingMaterial,
    TechnicalConstructionBuildingMaterial,
)
from api.models.query import (
    BuildingMaterialDraft,
    BuildingMaterialResult,
    GroupByCount,
    GroupByResult,
)
from api.services.entity import WORKFLOW_FIELDS, EntityService
from api.services.s3 import s3_client
from api.services.search import EntityIndexer
from api.utils.files import moveTempFile


class BuildingMaterialQueryBuilder(QueryBuilder):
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
            query = query.options(selectinload(BuildingMaterial.natural_resources))
        return start, end, query

    def _apply_joins(self, query, filter):
        query = query.distinct()
        return query


class BuildingMaterialService(EntityService):
    def __init__(self, session: AsyncSession):
        super().__init__(session, "building-material")

    async def reIndexAll(self) -> int:
        """Index all building materials that were published"""
        indexService = EntityIndexer()
        # delete documents of this type
        indexService.deleteEntities(self.entityType)
        # add all documents
        count = 0
        for entity in (await self.session.exec(select(BuildingMaterial))).all():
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
        debug(f"Published {count} building materials")
        return count

    async def count(self) -> int:
        """Count all building materials"""
        count = (await self.session.exec(text("select count(id) from BuildingMaterial"))).scalar()
        return count

    async def count_group_by(self, filter: dict, group_by: str) -> dict:
        """Count all building materials matching filter"""
        builder = BuildingMaterialQueryBuilder(BuildingMaterial, filter, [], [], {})

        # Do a query to satisfy total count
        count_query = builder.build_group_query_with_joins(filter, getattr(BuildingMaterial, group_by))
        group_by_count_res = await self.session.exec(count_query)
        group_by_counts = group_by_count_res.all()

        # Convert to dict
        return GroupByResult(
            field=group_by,
            counts=[GroupByCount(value=str(item[0]) if item[0] else None, count=item[1]) for item in group_by_counts],
        )

    async def get(self, id: int) -> BuildingMaterial:
        """Get a building material by id"""
        res = await self.session.exec(select(BuildingMaterial).where(BuildingMaterial.id == id))
        entity = res.one_or_none()
        if not entity:
            raise HTTPException(status_code=404, detail="Building material not found")
        return entity

    async def delete(self, id: int) -> BuildingMaterial:
        """Delete a building material by id"""
        res = await self.session.exec(
            select(BuildingMaterial)
            .where(BuildingMaterial.id == id)
            .options(selectinload(BuildingMaterial.natural_resources))
        )
        entity = res.one_or_none()
        if not entity:
            raise HTTPException(status_code=404, detail="Building material not found")
        await s3_client.delete_files(f"{self.folder}/{entity.id}")
        entity.natural_resources.clear()
        await self.session.delete(entity)
        await self.session.commit()
        # delete from index
        EntityIndexer().deleteEntity(self.entityType, entity.id)
        return entity

    async def find(self, filter: dict, fields: list, sort: list, range: list) -> BuildingMaterialResult:
        """Get all building materials matching filter and range"""
        builder = BuildingMaterialQueryBuilder(BuildingMaterial, filter, sort, range, {})

        # Do a query to satisfy total count
        count_query = builder.build_count_query_with_joins(filter)
        total_count_query = await self.session.exec(count_query)
        total_count = total_count_query.one()

        # Main query
        start, end, query = builder.build_query_with_joins(total_count, filter, fields)

        # Execute query
        results = await self.session.exec(query)
        entities = results.all()

        return BuildingMaterialResult(total=total_count, skip=start, limit=end - start + 1, data=entities)

    async def create(self, payload: BuildingMaterialDraft, user: User = None) -> BuildingMaterial:
        """Create a new building material"""
        entity = BuildingMaterial(**payload.model_dump(exclude=WORKFLOW_FIELDS))
        entity.created_at = datetime.now(UTC)
        entity.updated_at = datetime.now(UTC)
        if user:
            entity.created_by = user.username
            entity.updated_by = user.username
        # handle relationships
        new_nrs = await self._get_natural_resources(payload.natural_resource_ids)
        entity.natural_resources.clear()
        entity.natural_resources.extend(new_nrs)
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
        return entity

    def can_edit(self, entity: BuildingMaterial, user: User) -> bool:
        if entity.authors and f"user:{user.id}" in entity.authors:
            return True
        return super().can_edit(entity, user)

    async def update(self, id: int, payload: BuildingMaterialDraft, user: User = None) -> BuildingMaterial:
        """Update a building material"""
        res = await self.session.exec(
            select(BuildingMaterial)
            .where(BuildingMaterial.id == id)
            .options(selectinload(BuildingMaterial.natural_resources))
        )
        entity = res.one_or_none()
        if not entity:
            raise HTTPException(status_code=404, detail="Building material not found")
        # check edit permission
        if not self.can_edit(entity, user):
            raise HTTPException(status_code=403, detail="Not enough permissions")
        for key, value in payload.model_dump(exclude=WORKFLOW_FIELDS).items():
            debug(f"{key}: {value}")
            if key not in [
                "id",
                "created_at",
                "updated_at",
                "created_by",
                "updated_by",
                "natural_resource_ids",
                "published_at",
                "published_by",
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
        new_nrs = await self._get_natural_resources(payload.natural_resource_ids)
        entity.natural_resources.clear()
        entity.natural_resources.extend(new_nrs)
        await self.session.commit()
        return entity

    async def set_state(self, id: int, state: str, user: User = None) -> None:
        """Set the state of a building material by id"""
        entity = await self.get(id)
        entity = await self.apply_state(entity, state, user)
        await self.session.commit()

    async def set_assignee(self, id: int, assignee: str | None, user: User = None) -> None:
        """Set the assignee of a building material by id"""
        entity = await self.get(id)
        await self.assign(entity, assignee, user)

    async def index(self, id: int, user: User = None) -> None:
        """Publish a building material by id"""
        entity = await self.get(id)
        await EntityIndexer().updateEntity(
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
        """Unpublish a building material by id"""
        entity = await self.get(id)
        EntityIndexer().deleteEntity(self.entityType, entity.id)
        entity.published_at = None
        entity.published_by = None
        entity.state = "draft"
        entity.assigned_to = None
        entity.assigned_at = None
        await self.session.commit()

    def _makeTags(self, entity: BuildingMaterial) -> list[str]:
        tags = []
        if entity.types:
            tags.extend(entity.types)
        if entity.materials:
            tags.extend(entity.materials)
        return tags

    async def _makeRelations(self, entity: BuildingMaterial) -> list[str]:
        relations = (
            await self.session.exec(
                select(BuildingMaterialNaturalResource).where(
                    BuildingMaterialNaturalResource.building_material_id == entity.id
                )
            )
        ).all()
        relates_to = [f"natural-resource:{rel.natural_resource_id}" for rel in relations]
        relations = (
            await self.session.exec(
                select(TechnicalConstructionBuildingMaterial).where(
                    TechnicalConstructionBuildingMaterial.building_material_id == entity.id
                )
            )
        ).all()
        relates_to.extend([f"technical-construction:{rel.technical_construction_id}" for rel in relations])
        relations = (
            await self.session.exec(
                select(BuildingBuildingMaterial).where(BuildingBuildingMaterial.building_material_id == entity.id)
            )
        ).all()
        relates_to.extend([f"building:{rel.building_id}" for rel in relations])
        relations = (
            await self.session.exec(
                select(ProfessionalBuildingMaterial).where(
                    ProfessionalBuildingMaterial.building_material_id == entity.id
                )
            )
        ).all()
        relates_to.extend([f"professional:{rel.professional_id}" for rel in relations])
        return relates_to

    async def _get_natural_resources(self, ids: list[int]):
        return await self.session.exec(select(NaturalResource).filter(NaturalResource.id.in_(ids)))
