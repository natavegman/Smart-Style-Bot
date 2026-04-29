"""
FSM-состояния для бота.
"""
from aiogram.fsm.state import State, StatesGroup


class UploadGarment(StatesGroup):
    """Состояния загрузки новой вещи."""

    waiting_for_photo = State()
    waiting_for_category = State()


class Profile(StatesGroup):
    """Состояния профиля (фото в полный рост для образов)."""

    waiting_for_photo = State()


class Stylist(StatesGroup):
    """Состояния подбора образа по поводу (Этапы 3–4)."""

    waiting_for_occasion = State()
