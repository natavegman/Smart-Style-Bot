"""
Клавиатуры бота.
"""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton


def get_main_menu() -> ReplyKeyboardMarkup:
    """Главное меню: гардероб, загрузка, собрать лук, профиль."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="🧥 Мой гардероб"),
                KeyboardButton(text="➕ Загрузить вещь"),
            ],
            [
                KeyboardButton(text="🎲 Собрать лук"),
                KeyboardButton(text="👤 Мой профиль"),
            ],
        ],
        resize_keyboard=True,
    )


def get_categories_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура выбора категории вещи."""
    buttons = [
        [InlineKeyboardButton(text="Верх", callback_data="category:top")],
        [InlineKeyboardButton(text="Низ", callback_data="category:bottom")],
        [InlineKeyboardButton(text="Платья", callback_data="category:dress")],
        [InlineKeyboardButton(text="Обувь", callback_data="category:shoes")],
        [InlineKeyboardButton(text="Верхняя одежда", callback_data="category:outerwear")],
        [InlineKeyboardButton(text="Аксессуары", callback_data="category:accessory")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)
