"""
Модель User.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base


class User(Base):
    """Пользователь."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    # Физические параметры (nullable — пользователь может ввести позже)
    gender: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # male, female, other
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # рост в см
    weight: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # вес в кг
    chest: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # обхват груди в см
    waist: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # обхват талии в см
    hips: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # обхват бёдер в см
    clothing_size: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)  # S, M, L...

    # Фото в полный рост для Virtual Try-On (VTO)
    profile_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    garments: Mapped[list["Garment"]] = relationship(
        "Garment",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} telegram_id={self.telegram_id} username={self.username}>"
