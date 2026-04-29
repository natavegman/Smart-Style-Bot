from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.garment import Garment


class GarmentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, garment_id: int, user_id: Optional[int] = None) -> Optional[Garment]:
        result = await self.db.get(Garment, garment_id)
        if result is None or (user_id is not None and result.user_id != user_id):
            return None
        return result

    async def list_by_user(self, user_id: int, category: Optional[str] = None) -> list[Garment]:
        stmt = select(Garment).where(Garment.user_id == user_id)
        if category is not None:
            stmt = stmt.where(Garment.category == category)
        stmt = stmt.order_by(Garment.created_at.desc())
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        user_id: int,
        image_path: str,
        *,
        category: Optional[str] = None,
    ) -> Garment:
        garment = Garment(user_id=user_id, image_path=image_path, category=category)
        self.db.add(garment)
        await self.db.commit()
        await self.db.refresh(garment)
        return garment

    async def update(self, garment_id: int, user_id: int, **kwargs) -> Optional[Garment]:
        g = await self.get_by_id(garment_id, user_id=user_id)
        if not g:
            return None
        for key, value in kwargs.items():
            if hasattr(g, key):
                setattr(g, key, value)
        await self.db.commit()
        await self.db.refresh(g)
        return g

    async def delete(self, garment_id: int, user_id: int) -> bool:
        g = await self.get_by_id(garment_id, user_id=user_id)
        if not g:
            return False
        await self.db.delete(g)
        await self.db.commit()
        return True
