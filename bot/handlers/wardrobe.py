import asyncio
import io
import os
from pathlib import Path

from PIL import Image
from aiogram import Router, F, types, Bot
from aiogram.filters import Command, or_f
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from sqlalchemy import select, func
from backend.app.core.db import AsyncSessionLocal
from backend.app.core.logger import logger
from backend.app.models.garment import Garment
from backend.app.models.user import User

router = Router()

# Корень проекта (для абсолютных путей к фото)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_image_path(image_path: str) -> Path:
    """Преобразует путь из БД в абсолютный. Обрабатывает относительные пути."""
    p = Path(image_path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p


def _resize_for_carousel(path: Path, max_size: int = 640) -> bytes:
    """
    Уменьшает изображение до max_size по большей стороне и отдаёт JPEG.
    JPEG без прозрачности — в разы меньше PNG, фото в карусели грузится быстрее.
    """
    img = Image.open(path).convert("RGBA")
    w, h = img.size
    if w > max_size or h > max_size:
        if w > h:
            new_w, new_h = max_size, int(h * max_size / w)
        else:
            new_w, new_h = int(w * max_size / h), max_size
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    # Фон белый, сохраняем как JPEG — маленький объём, быстрая загрузка
    bg = Image.new("RGB", img.size, (255, 255, 255))
    bg.paste(img, mask=img.split()[3])
    buf = io.BytesIO()
    bg.save(buf, format="JPEG", quality=85, optimize=True)
    return buf.getvalue()


# --- ГЕНЕРАТОР КЛАВИАТУРЫ ---
def get_pagination_keyboard(current_index, total_count, garment_id):
    buttons = []
    
    # Кнопки навигации: слева «Пред.» (⬅️), справа «След.» (➡️)
    nav_row = []
    if total_count > 1:
        nav_row.append(InlineKeyboardButton(text="⬅️ Пред.", callback_data=f"wardrobe:prev:{current_index}"))
        nav_row.append(InlineKeyboardButton(text=f"{current_index + 1}/{total_count}", callback_data="noop"))
        nav_row.append(InlineKeyboardButton(text="➡️ След.", callback_data=f"wardrobe:next:{current_index}"))
    buttons.append(nav_row)

    # Кнопка удаления
    buttons.append([InlineKeyboardButton(text="🗑 Удалить эту вещь", callback_data=f"wardrobe:delete:{garment_id}")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "wardrobe:open")
async def callback_open_wardrobe(callback: types.CallbackQuery, bot: Bot):
    """Открыть гардероб по кнопке после загрузки фото."""
    await callback.answer()
    telegram_id = callback.from_user.id
    await bot.send_chat_action(callback.message.chat.id, action="upload_photo")

    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalars().one_or_none()
        if not user:
            await callback.message.answer("Сначала нажмите /start для регистрации.")
            return
        stmt = select(Garment).where(Garment.user_id == user.id).order_by(Garment.id.desc())
        result = await session.execute(stmt)
        all_garments = list(result.scalars().all())
        garments = [g for g in all_garments if _resolve_image_path(g.image_path).exists()]
        if not garments:
            await callback.message.answer(
                "Ваш гардероб пока пуст или фото недоступны. "
                "Загрузите фото одежды, отправив изображение боту!"
            )
            return
        first_garment = garments[0]
        img_path = _resolve_image_path(first_garment.image_path)
        photo_bytes = await asyncio.to_thread(_resize_for_carousel, img_path)
        photo = BufferedInputFile(photo_bytes, filename="preview.jpg")
        caption = f"🏷 <b>Категория:</b> {first_garment.category or '—'}\n📅 Добавлено: {first_garment.created_at.strftime('%Y-%m-%d')}"
        await callback.message.answer_photo(
            photo=photo,
            caption=caption,
            reply_markup=get_pagination_keyboard(0, len(garments), first_garment.id),
        )


@router.callback_query(F.data == "noop")
async def callback_noop(callback: types.CallbackQuery):
    """Кнопка-счетчик не выполняет действий, только закрывает loading."""
    await callback.answer()


# --- ХЕНДЛЕР: ПОКАЗАТЬ ШКАФ (/my_wardrobe или кнопка) ---
@router.message(or_f(Command("my_wardrobe"), F.text == "🧥 Мой гардероб"))
async def cmd_my_wardrobe(message: types.Message, bot: Bot):
    telegram_id = message.from_user.id
    await bot.send_chat_action(message.chat.id, action="upload_photo")  # Сразу показываем, что загружаем

    async with AsyncSessionLocal() as session:
        # 1. Получаем ID пользователя
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalars().one_or_none()

        if not user:
            await message.answer("Сначала нажмите /start для регистрации.")
            return

        # 2. Загружаем все вещи пользователя, оставляем только с существующими файлами
        stmt = select(Garment).where(Garment.user_id == user.id).order_by(Garment.id.desc())
        result = await session.execute(stmt)
        all_garments = list(result.scalars().all())
        garments = [g for g in all_garments if _resolve_image_path(g.image_path).exists()]

        if not garments:
            await message.answer(
                "Ваш гардероб пока пуст или фото недоступны. "
                "Загрузите фото одежды, отправив изображение боту!"
            )
            return

        # Показываем первую вещь (уменьшенную для быстрой отправки)
        first_garment = garments[0]
        img_path = _resolve_image_path(first_garment.image_path)
        photo_bytes = await asyncio.to_thread(_resize_for_carousel, img_path)
        photo = BufferedInputFile(photo_bytes, filename="preview.jpg")

        caption = f"🏷 <b>Категория:</b> {first_garment.category or '—'}\n📅 Добавлено: {first_garment.created_at.strftime('%Y-%m-%d')}"

        await message.answer_photo(
            photo=photo,
            caption=caption,
            reply_markup=get_pagination_keyboard(0, len(garments), first_garment.id),
        )


# --- ХЕНДЛЕР: НАВИГАЦИЯ (Влево/Вправо) ---
@router.callback_query(F.data.startswith("wardrobe:prev") | F.data.startswith("wardrobe:next"))
async def process_pagination(callback: types.CallbackQuery, bot: Bot):
    await callback.answer()  # Сразу убираем loading, чтобы кнопки не "зависали"
    await bot.send_chat_action(callback.message.chat.id, action="upload_photo")

    parts = callback.data.split(":")
    action = parts[1]
    current_index = int(parts[2])
    telegram_id = callback.from_user.id

    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalars().one_or_none()
        
        if not user:
            return

        stmt = select(Garment).where(Garment.user_id == user.id).order_by(Garment.id.desc())
        result = await session.execute(stmt)
        all_garments = list(result.scalars().all())
        garments = [g for g in all_garments if _resolve_image_path(g.image_path).exists()]

        if not garments:
            await callback.message.delete()
            await callback.message.answer("Гардероб пуст.")
            return

        total = len(garments)
        if action == "prev":
            new_index = (current_index - 1) % total
        else:
            new_index = (current_index + 1) % total

        garment = garments[new_index]
        img_path = _resolve_image_path(garment.image_path)

        # Ресайз — меньший объём = быстрее отправка
        photo_bytes = await asyncio.to_thread(_resize_for_carousel, img_path)
        media = InputMediaPhoto(
            media=BufferedInputFile(photo_bytes, filename="preview.jpg"),
            caption=f"🏷 <b>Категория:</b> {garment.category or '—'}\n📅 Добавлено: {garment.created_at.strftime('%Y-%m-%d')}",
        )

        try:
            await callback.message.edit_media(
                media=media,
                reply_markup=get_pagination_keyboard(new_index, total, garment.id),
            )
        except Exception as e:
            logger.error("Ошибка edit_media при навигации (index %s→%s): %s", current_index, new_index, e)
            try:
                await callback.message.answer(
                    f"Не удалось обновить карусель ({new_index + 1}/{total}). Попробуйте ещё раз или откройте /my_wardrobe заново."
                )
            except Exception:
                pass


# --- ХЕНДЛЕР: УДАЛЕНИЕ ---
@router.callback_query(F.data.startswith("wardrobe:delete:"))
async def process_delete(callback: types.CallbackQuery):
    garment_id = int(callback.data.split(":")[2])
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Garment).where(Garment.id == garment_id))
        garment = result.scalars().one_or_none()

        if garment:
            img_path = _resolve_image_path(garment.image_path)
            # Удаляем файл с диска только если больше ни одна вещь на него не ссылается
            other = await session.execute(
                select(func.count()).select_from(Garment).where(
                    Garment.image_path == garment.image_path,
                    Garment.id != garment.id,
                )
            )
            others_count = other.scalar() or 0
            if others_count == 0 and img_path.exists():
                try:
                    os.remove(img_path)
                except OSError:
                    pass
            await session.delete(garment)
            await session.commit()
            try:
                await callback.answer("Вещь удалена! 🗑")
            except Exception:
                pass
            
            # Проверяем, осталось ли что-то
            user_res = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
            user = user_res.scalars().one_or_none()
            if user:
                count_res = await session.execute(select(func.count()).select_from(Garment).where(Garment.user_id == user.id))
                count = count_res.scalar() or 0
            else:
                count = 0

            if count > 0:
                await callback.message.delete()
                await callback.message.answer("Вещь удалена. Нажмите /my_wardrobe, чтобы обновить список.")
            else:
                await callback.message.delete()
                await callback.message.answer("Гардероб теперь пуст.")
        else:
            try:
                await callback.answer("Вещь уже удалена.")
            except Exception:
                pass
