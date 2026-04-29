from aiogram import Router, types
from aiogram.filters import Command
from sqlalchemy import select
from backend.app.core.db import AsyncSessionLocal
from backend.app.models.user import User
from bot.keyboards import get_main_menu

router = Router()


@router.message(Command("start"))
async def cmd_start(message: types.Message):
    """
    Обработчик команды /start.
    1. Проверяет, есть ли пользователь в базе.
    2. Если нет — СОЗДАЕТ его.
    3. Если есть — приветствует.
    """
    telegram_id = message.from_user.id
    username = message.from_user.username or message.from_user.full_name or str(telegram_id)
    full_name = message.from_user.full_name

    async with AsyncSessionLocal() as session:
        # 1. Ищем пользователя
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()

        if user:
            # СЦЕНАРИЙ: Пользователь уже есть
            # Если у него заполнен рост, показываем персонализированное приветствие
            if user.height:
                await message.answer(
                    f"С возвращением, {full_name}! 👋\n"
                    f"Я помню ваши параметры (Рост: {user.height} см).\n\n"
                    f"Вы можете загрузить новое фото одежды или посмотреть гардероб.",
                    reply_markup=get_main_menu(),
                )
            else:
                await message.answer(
                    f"Рад видеть вас снова, {full_name}! 👋\n"
                    f"Готов разбирать ваш гардероб.",
                    reply_markup=get_main_menu(),
                )
        else:
            # СЦЕНАРИЙ: Новый пользователь -> РЕГИСТРИРУЕМ
            new_user = User(
                telegram_id=telegram_id,
                username=username,
                # Пока ставим null для параметров, позже тут запустим анкету
                height=None, 
                weight=None
            )
            session.add(new_user)
            await session.commit()
            
            await message.answer(
                f"Привет, {full_name}! Добро пожаловать в Smart Style Bot. 🤖🧥\n\n"
                f"Я создал для вас профиль.\n"
                f"Сейчас вы можете просто прислать мне фото вашей одежды, и я добавлю её в ваш виртуальный шкаф!",
                reply_markup=get_main_menu(),
            )
