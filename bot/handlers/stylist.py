"""
Генератор образов (Outfit Visualizer): подбор по поводу (generate_outfit_advice), Lookbook и 2D-наложение.
Этапы 3–4: пользователь вводит повод → Gemini выбирает вещи → совет + кнопки визуализации.
"""
import asyncio
import os
import uuid
from pathlib import Path

from aiogram import Router, Bot, F, types
from aiogram.filters import Command, or_f
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select

from backend.app.core.ai_client import generate_outfit_advice
from backend.app.core.collage_maker import create_lookbook, create_2d_overlay
from backend.app.core.db import AsyncSessionLocal
from backend.app.core.storage import get_absolute_path
from backend.app.models.garment import Garment
from backend.app.models.user import User
from backend.app.core.logger import logger
from bot.keyboards import get_main_menu
from bot.states import Stylist

router = Router()

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

def _resolve_image_path(image_path: str) -> Path:
    """Преобразует путь из БД в абсолютный."""
    p = Path(image_path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p


@router.message(or_f(Command("create_look"), F.text == "🎲 Собрать лук"))
async def cmd_create_look(message: types.Message, state: FSMContext):
    """Запрашивает повод у пользователя (Этапы 3–4: подбор по поводу)."""
    telegram_id = message.from_user.id
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalar_one_or_none()
        if not user:
            await message.answer(
                "Сначала нажмите /start для регистрации.",
                reply_markup=get_main_menu(),
            )
            return
        stmt = select(Garment).where(Garment.user_id == user.id)
        result = await session.execute(stmt)
        user_garments = list(result.scalars().all())

    if not user_garments:
        await message.answer(
            "Ваш гардероб пока пуст. Пожалуйста, добавьте вещи, чтобы я мог собрать образ!",
            reply_markup=get_main_menu(),
        )
        return

    await state.set_state(Stylist.waiting_for_occasion)
    await message.answer(
        "Напишите повод (например: <i>в офис</i>, <i>на свидание</i>, <i>на прогулку</i>):",
        reply_markup=get_main_menu(),
    )


@router.message(Stylist.waiting_for_occasion, F.text)
async def occasion_received(message: types.Message, bot: Bot, state: FSMContext):
    """
    Обработка ввода повода: загрузка гардероба, вызов generate_outfit_advice, отправка совета и кнопок визуализации.
    """
    user_occasion_text = (message.text or "").strip()
    if not user_occasion_text:
        await message.answer("Напишите повод текстом.")
        return

    telegram_id = message.from_user.id
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalar_one_or_none()
        if not user:
            await state.clear()
            await message.answer("Сначала /start", reply_markup=get_main_menu())
            return
        stmt = select(Garment).where(Garment.user_id == user.id)
        result = await session.execute(stmt)
        user_garments = list(result.scalars().all())

    if not user_garments:
        await state.clear()
        await message.answer(
            "Ваш гардероб пока пуст. Пожалуйста, добавьте вещи, чтобы я мог собрать образ!",
            reply_markup=get_main_menu(),
        )
        return

    # Форматирование для AI (в модели нет description/color — используем category)
    wardrobe_items = [
        {
            "id": g.id,
            "category": (g.category or "clothing").lower().replace(" ", "_"),
            "description": g.category or "clothing",
            "color": "—",
        }
        for g in user_garments
    ]

    status_msg = await message.answer("Анализирую ваш гардероб и подбираю образ... 🪄")
    await bot.send_chat_action(message.chat.id, action="typing")

    ai_response = await asyncio.to_thread(generate_outfit_advice, wardrobe_items, user_occasion_text)
    await state.clear()

    selected_ids = ai_response.get("selected_ids") or []
    advice = (ai_response.get("advice") or "Отличный выбор на каждый день!").strip()

    if not selected_ids:
        try:
            await status_msg.edit_text(
                f"Стилист не смог подобрать образ. Попробуйте другой повод или добавьте вещи.\n\n{advice}",
                reply_markup=get_main_menu(),
            )
        except Exception:
            await message.answer(f"{advice}", reply_markup=get_main_menu())
        return

    ids_str = "_".join(map(str, selected_ids))
    vis_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👗 Lookbook (Коллаж)",
                    callback_data=f"vis_lookbook:{ids_str}",
                ),
                InlineKeyboardButton(
                    text="🧍‍♀️ На мне (2D)",
                    callback_data=f"vis_2d:{ids_str}",
                ),
            ]
        ]
    )

    try:
        await status_msg.edit_text(
            f"✨ <b>Совет стилиста</b>\n\n{advice}",
            reply_markup=vis_kb,
        )
    except Exception:
        await message.answer(
            f"✨ <b>Совет стилиста</b>\n\n{advice}",
            reply_markup=vis_kb,
        )


def _parse_garment_ids_from_callback(callback_data: str, prefix: str) -> list[int]:
    """
    Достаёт список ID из callback_data.
    Формат: vis_lookbook:1_4 или vis_lookbook:3 (платье). Также поддерживается старый vis_lookbook:1:4.
    """
    if not callback_data.startswith(prefix):
        return []
    rest = callback_data[len(prefix) :].lstrip(":")
    if "_" in rest:
        ids_str_list = rest.split("_")
    elif ":" in rest:
        ids_str_list = rest.split(":")
    else:
        ids_str_list = [rest] if rest else []
    ids = []
    for s in ids_str_list:
        try:
            ids.append(int(s.strip()))
        except ValueError:
            continue
    return ids


@router.callback_query(F.data.startswith("vis_lookbook:"))
async def cb_vis_lookbook(callback: types.CallbackQuery, bot: Bot):
    """Генерация Lookbook-коллажа по выбранному луку (1 или 2 вещи по selected_ids)."""
    try:
        await callback.answer()
    except Exception:
        pass

    garment_ids = _parse_garment_ids_from_callback(callback.data, "vis_lookbook")
    if not garment_ids:
        await callback.message.answer("Ошибка данных. Соберите лук заново.")
        return

    telegram_id = callback.from_user.id
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalar_one_or_none()
        if not user:
            await callback.message.answer("Сначала /start")
            return
        garments_by_id = {}
        for gid in garment_ids:
            res = await session.execute(select(Garment).where(Garment.id == gid, Garment.user_id == user.id))
            g = res.scalar_one_or_none()
            if g:
                garments_by_id[gid] = g
        ordered_garments = [garments_by_id[gid] for gid in garment_ids if gid in garments_by_id]

    if not ordered_garments:
        await callback.message.answer("Вещи не найдены. Соберите лук заново.")
        return

    garment_paths = [str(_resolve_image_path(g.image_path)) for g in ordered_garments]
    if not all(os.path.exists(p) for p in garment_paths):
        await callback.message.answer("Файлы вещей не найдены.")
        return

    await callback.message.answer("⏳ Собираю Lookbook...")
    await bot.send_chat_action(callback.message.chat.id, action="upload_photo")

    temp_dir = Path("temp")
    temp_dir.mkdir(exist_ok=True)
    out_path = str(temp_dir / f"lookbook_{telegram_id}_{uuid.uuid4().hex[:8]}.png")
    try:
        await asyncio.to_thread(create_lookbook, garment_paths, out_path)
    except Exception as e:
        logger.exception("Lookbook: %s", e)
        await callback.message.answer("Не удалось создать Lookbook. Попробуйте позже.")
        return

    try:
        from aiogram.types import FSInputFile
        await callback.message.answer_photo(FSInputFile(out_path), caption="👗 Lookbook")
    except Exception as e:
        logger.error("Отправка Lookbook: %s", e)
        await callback.message.answer("Не удалось отправить фото.")
    finally:
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass


@router.callback_query(F.data.startswith("vis_2d:"))
async def cb_vis_2d(callback: types.CallbackQuery, bot: Bot):
    """2D-наложение первой вещи лука на фото пользователя (1 или 2 selected_ids)."""
    try:
        await callback.answer()
    except Exception:
        pass

    garment_ids = _parse_garment_ids_from_callback(callback.data, "vis_2d")
    if not garment_ids:
        await callback.message.answer("Ошибка данных. Соберите лук заново.")
        return

    telegram_id = callback.from_user.id
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalar_one_or_none()
        if not user:
            await callback.message.answer("Сначала /start")
            return
        if not user.profile_image_path:
            await callback.message.answer(
                "Для «На мне (2D)» нужно фото в профиле.\n«👤 Мой профиль» → загрузите фото в полный рост.",
                reply_markup=get_main_menu(),
            )
            return
        first_g = None
        for gid in garment_ids:
            res = await session.execute(select(Garment).where(Garment.id == gid, Garment.user_id == user.id))
            g = res.scalar_one_or_none()
            if g:
                first_g = g
                break
    if not first_g:
        await callback.message.answer("Вещь не найдена. Соберите лук заново.")
        return

    person_path = str(get_absolute_path(user.profile_image_path))
    garment_path = str(_resolve_image_path(first_g.image_path))
    if not os.path.exists(person_path):
        await callback.message.answer("Фото профиля не найдено. Загрузите заново в «👤 Мой профиль».")
        return
    if not os.path.exists(garment_path):
        await callback.message.answer("Файл вещи не найден.")
        return

    cat = (first_g.category or "").lower()
    if any(x in cat for x in ("top", "shirt", "sweater", "hoodie", "blouse", "jacket", "upper", "outerwear")):
        category_for_overlay = "upper_body"
    elif any(x in cat for x in ("bottom", "jeans", "pants", "skirt", "shorts", "lower")):
        category_for_overlay = "lower_body"
    else:
        category_for_overlay = "upper_body"

    await callback.message.answer("⏳ Накладываю образ на вас (2D)...")
    await bot.send_chat_action(callback.message.chat.id, action="upload_photo")

    temp_dir = Path("temp")
    temp_dir.mkdir(exist_ok=True)
    out_path = str(temp_dir / f"2d_{telegram_id}_{uuid.uuid4().hex[:8]}.jpg")
    try:
        await asyncio.to_thread(
            create_2d_overlay,
            person_path,
            garment_path,
            category_for_overlay,
            out_path,
        )
    except Exception as e:
        logger.exception("2D Overlay: %s", e)
        await callback.message.answer("Не удалось создать 2D-наложение. Попробуйте позже.")
        return

    try:
        from aiogram.types import FSInputFile
        await callback.message.answer_photo(FSInputFile(out_path), caption="🧍‍♀️ На мне (2D)")
    except Exception as e:
        logger.error("Отправка 2D: %s", e)
        await callback.message.answer("Не удалось отправить фото.")
    finally:
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass




