"""
Профиль пользователя: фото в полный рост для образов (в будущем — для VTO).
"""
import os
from pathlib import Path

from aiogram import Router, Bot, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select

from backend.app.core.db import AsyncSessionLocal
from backend.app.core.storage import save_profile_image, get_absolute_path
from backend.app.models.user import User
from bot.keyboards import get_main_menu
from bot.states import Profile

router = Router()

PROFILE_PHOTO_HINT = (
    "📷 <b>Фото в полный рост</b>\n\n"
    "Загрузите своё фото <b>в полный рост</b> на нейтральном фоне. "
    "Стойте прямо, ноги в кадре — так образы и луки будут выглядеть лучше."
)


@router.message(Command("profile"))
@router.message(F.text == "👤 Мой профиль")
async def cmd_profile(message: types.Message, state: FSMContext, bot: Bot):
    """Показать статус профиля и предложить загрузить фото в полный рост."""
    await state.clear()

    telegram_id = message.from_user.id
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()

    if not user:
        await message.answer(
            "Сначала нажмите /start для регистрации.",
            reply_markup=get_main_menu(),
        )
        return

    if user.profile_image_path:
        # Показываем текущее фото
        abs_path = get_absolute_path(user.profile_image_path)
        if abs_path.exists():
            try:
                from aiogram.types import FSInputFile
                await message.answer_photo(
                    FSInputFile(abs_path),
                    caption=(
                        "✅ У вас есть фото в профиле.\n\n"
                        "Хотите заменить? Отправьте новое фото."
                    ),
                    reply_markup=get_main_menu(),
                )
            except Exception:
                await message.answer(
                    "✅ Фото профиля загружено.\n\nОтправьте новое фото, чтобы заменить.",
                    reply_markup=get_main_menu(),
                )
        else:
            await message.answer(
                "Файл фото не найден. Загрузите новое фото.",
                reply_markup=get_main_menu(),
            )
    else:
        await message.answer(
            f"👤 <b>Мой профиль</b>\n\n"
            f"Фото в полный рост не загружено.\n\n"
            f"{PROFILE_PHOTO_HINT}\n\n"
            f"Отправьте фото:",
            reply_markup=get_main_menu(),
        )

    await state.set_state(Profile.waiting_for_photo)


@router.message(Profile.waiting_for_photo, F.photo | F.document)
async def profile_photo_received(message: types.Message, state: FSMContext, bot: Bot):
    """Принять и сохранить фото профиля."""
    telegram_id = message.from_user.id
    file_id = None
    ext = ".jpg"

    if message.photo:
        photo = message.photo[-1]
        file_id = photo.file_id
    elif message.document:
        doc = message.document
        if not doc.mime_type or not doc.mime_type.startswith("image/"):
            await message.answer("Нужно изображение (jpg, png). Попробуйте снова.")
            return
        file_id = doc.file_id
        ext = os.path.splitext(doc.file_name or "img.jpg")[1] or ".jpg"

    if not file_id:
        await message.answer("Не удалось получить фото. Попробуйте снова.")
        return

    temp_dir = Path("temp")
    temp_dir.mkdir(exist_ok=True)
    temp_path = temp_dir / f"profile_{telegram_id}{ext}"
    await bot.download(file_id, destination=temp_path)

    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(User).where(User.telegram_id == telegram_id))
            user = result.scalar_one_or_none()
            if not user:
                await message.answer("Ошибка: пользователь не найден. /start")
                await state.clear()
                return

            rel_path = save_profile_image(user.id, temp_path)
            user.profile_image_path = rel_path
            await session.commit()

        await message.answer(
            "✅ Фото профиля сохранено!",
            reply_markup=get_main_menu(),
        )
    except Exception as e:
        from backend.app.core.logger import logger
        logger.exception("Ошибка сохранения фото профиля: %s", e)
        await message.answer("Не удалось сохранить фото. Попробуйте позже.")
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass

    await state.clear()


@router.message(Profile.waiting_for_photo, F.text)
async def profile_cancel(message: types.Message, state: FSMContext):
    """Любой текст — выход из режима загрузки."""
    await state.clear()
    await message.answer("Отменено.", reply_markup=get_main_menu())
