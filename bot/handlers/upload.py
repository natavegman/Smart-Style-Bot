import os
import asyncio
import uuid
from aiogram import Router, F, Bot, types
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select

from bot.states import UploadGarment, Profile
from bot.keyboards import get_categories_keyboard, get_main_menu
from backend.app.core.garment_processing import process_garment_as_is
from backend.app.core.db import AsyncSessionLocal
from backend.app.models.garment import Garment
from backend.app.models.user import User
from backend.app.core.logger import logger

router = Router()

TEMP_DIR = "temp"
if not os.path.exists(TEMP_DIR):
    os.makedirs(TEMP_DIR)

# Один приём фото на пользователя; несколько фото подряд складываются в очередь
_upload_locks = {}
# Ключ в state для очереди путей к ещё не обработанным фото
PHOTO_QUEUE_KEY = "photo_queue"

# --- ХЕНДЛЕР: КНОПКА «Загрузить вещь» ---
@router.message(F.text == "➕ Загрузить вещь")
async def prompt_upload(message: types.Message):
    """Подсказка: отправить фото одежды."""
    await message.answer(
        "Отправьте фото одежды (изображение или файл jpg/png).",
        reply_markup=get_main_menu(),
    )


# --- ХЕНДЛЕР: ПРИНИМАЕТ И ФОТО, И ДОКУМЕНТЫ ---
# Не перехватывать фото, когда пользователь загружает фото профиля
@router.message(~StateFilter(Profile.waiting_for_photo), F.photo | F.document)
async def upload_photo(message: types.Message, state: FSMContext, bot: Bot):
    """
    Принимаем одно или несколько фото подряд. Первое — «текущее», остальные попадают в очередь.
    После выбора категории для текущего автоматически запрашивается категория для следующего из очереди.
    """
    user_id = message.from_user.id
    lock = _upload_locks.setdefault(user_id, asyncio.Lock())

    async with lock:
        current = await state.get_state() or ""
        file_id = None
        file_name = "unknown.jpg"

        if message.photo:
            photo = message.photo[-1]
            file_id = photo.file_id
            file_name = f"{file_id}.jpg"
        elif message.document:
            doc = message.document
            if not doc.mime_type or not doc.mime_type.startswith("image/"):
                await message.answer("📂 Это файл, но не картинка. Пожалуйста, пришлите фото одежды (jpg, png).")
                return
            file_id = doc.file_id
            file_name = doc.file_name or f"{file_id}.jpg"

        if not file_id:
            await message.answer("Не удалось распознать фото. Попробуйте снова.")
            return

        # Уникальное имя, чтобы несколько фото подряд не перезаписывали одно и то же
        unique_suffix = uuid.uuid4().hex[:8]
        safe_name = os.path.splitext(file_name)[0] + f"_{unique_suffix}.jpg"
        file_path = os.path.join(TEMP_DIR, safe_name)
        await bot.download(file_id, destination=file_path)

        if "waiting_for_category" in current:
            # Уже ждём категорию — добавляем это фото в очередь
            data = await state.get_data()
            queue = list(data.get(PHOTO_QUEUE_KEY) or [])
            queue.append(file_path)
            await state.update_data(photo_queue=queue)
            total = 1 + len(queue)
            await message.answer(
                f"📎 Добавлено в очередь (всего {total}). "
                "Сначала выберите категорию для текущего фото выше, затем обработаем следующие."
            )
            return

        # Первое фото — делаем текущим и просим категорию
        await state.update_data(temp_photo_path=file_path, photo_queue=[])
        await state.set_state(UploadGarment.waiting_for_category)

    await message.answer(
        "Отлично! В какую категорию добавим эту вещь?",
        reply_markup=get_categories_keyboard(),
    )


# --- ХЕНДЛЕР ВЫБОРА КАТЕГОРИИ ---
@router.callback_query(F.data.startswith("category:"))
async def process_category_selection(callback: types.CallbackQuery, state: FSMContext, bot: Bot):
    """
    Шаг 2: Обработка и сохранение (С ИСПРАВЛЕНИЕМ ID)
    """
    try:
        await callback.answer()  # Сразу отвечаем — rembg занимает ~15+ сек, callback истекает
    except Exception:
        pass  # query too old — не падаем, продолжаем обработку

    category = callback.data.split(":")[1]
    data = await state.get_data()
    input_path = data.get("temp_photo_path")
    queue = list(data.get(PHOTO_QUEUE_KEY) or [])

    if not input_path or not os.path.exists(input_path):
        await callback.message.answer("Ой, фото потерялось. Загрузите заново.")
        # Удаляем файлы из очереди, чтобы не засорять temp
        for p in queue:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        await state.clear()
        return

    status_msg = await callback.message.answer("⏳ Начинаю магию... (Сканирую фото)")
    await bot.send_chat_action(callback.message.chat.id, action="upload_photo")
    
    # Уникальное имя файла на каждую вещь — чтобы несколько вещей не ссылались на один файл
    base_name = os.path.splitext(os.path.basename(input_path))[0]
    unique = uuid.uuid4().hex[:8]
    output_filename = f"processed_{base_name}_{unique}.png"

    output_dir = "processed_wardrobe_v2"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    output_path = os.path.join(output_dir, output_filename)

    try:
        await status_msg.edit_text("✂️ Вырезаю фон... (Это тяжелая нейросеть, дай мне пару секунд)")

        # Запуск обработки
        success = await asyncio.to_thread(process_garment_as_is, input_path, output_path)

        if success:
            await status_msg.edit_text("✨ Почти готово! Сохраняю в шкаф...")

            async with AsyncSessionLocal() as session:
                # --- ИСПРАВЛЕНИЕ ОТ CURSOR: ИЩЕМ USER ID ---
                telegram_id = callback.from_user.id
                
                # Ищем пользователя в базе по telegram_id
                result = await session.execute(select(User).where(User.telegram_id == telegram_id))
                user = result.scalar_one_or_none()

                if not user:
                    await status_msg.edit_text("❌ Ошибка: Пользователь не найден. Нажмите /start для регистрации.")
                    await state.clear()
                    return

                # Теперь используем user.id (внутренний ID), а не telegram_id
                new_garment = Garment(
                    user_id=user.id,  # <--- ВОТ ЗДЕСЬ БЫЛА ОШИБКА, ТЕПЕРЬ ВЕРНО
                    image_path=output_path,
                    category=category
                )
                session.add(new_garment)
                await session.commit()
                # Нет необходимости в refresh, если мы не используем ID вещи прямо сейчас
                
            # Отправка результата
            result_photo = FSInputFile(output_path)
            caption_text = (
                f"✅ <b>Готово!</b> Вещь добавлена в категорию «{category}».\n\n"
                f"<i>💡 Совет: Если края вырезались неровно, попробуйте сфотографировать вещь "
                f"на контрастном фоне.</i>"
            )
            wardrobe_kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="🧥 Мой гардероб", callback_data="wardrobe:open")]]
            )
            await callback.message.answer_photo(
                result_photo, caption=caption_text, parse_mode="HTML", reply_markup=wardrobe_kb
            )
            await status_msg.delete()

            if os.path.exists(input_path):
                try:
                    os.remove(input_path)
                except OSError:
                    pass

            # Перечитываем очередь — второе фото могло прийти во время rembg
            data = await state.get_data()
            queue = list(data.get(PHOTO_QUEUE_KEY) or [])
            if queue:
                next_path = queue.pop(0)
                await state.update_data(temp_photo_path=next_path, photo_queue=queue)
                await callback.message.answer(
                    "Следующее фото. В какую категорию добавим?",
                    reply_markup=get_categories_keyboard(),
                )
            else:
                await state.clear()
            return

        else:
            await status_msg.edit_text("❌ Не удалось обработать фото. Попробуйте другое.")

    except Exception as e:
        logger.error(f"Ошибка в хендлере category_selection: {e}")
        await status_msg.edit_text("Произошла ошибка при обработке. Мы уже чиним!")

    # Очистка при ошибке или неуспешной обработке: удаляем файлы из очереди из temp
    try:
        data = await state.get_data()
        for p in data.get(PHOTO_QUEUE_KEY) or []:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
    except Exception:
        pass
    await state.clear()
