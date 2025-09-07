from aiogram import Router, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from .common import safe_edit_or_answer, return_to_main_menu, is_admin
from .states import AdminStates
from utils.storage import Storage
import logging

router = Router()
logger = logging.getLogger(__name__)

async def show_button_list(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Показывает список доступных кнопок и инлайн-кнопок для редактирования в заданном порядке.
    """
    buttons = await storage.get_buttons()
    inline_buttons = await storage.get_inline_buttons("ВХОД В ОТРЯД СВОБОДЫ🗽")
    if not buttons and not inline_buttons:
        await safe_edit_or_answer(message, "Нет доступных кнопок.", parse_mode="HTML")
        await return_to_main_menu(message, state)
        return

    inline_keyboard = []
    # Задаём желаемый порядок кнопок
    desired_order = [
        "ВХОД В ОТРЯД СВОБОДЫ🗽",
        "Что это?",
        "Тех.Поддержка",
        "Сообщение Пропуск в Отряд ✅"  
    ]

    # Добавляем основные кнопки в заданном порядке
    for btn_name in desired_order:
        if btn_name in buttons and btn_name != "Статистика и рефералы":
            status = "🟢" if buttons[btn_name].get("active", True) else "🔴"
            # Ограничиваем длину callback_data до 64 байт
            callback_data = f"btn_{btn_name}"
            if len(callback_data.encode('utf-8')) > 64:
                callback_data = f"btn_{btn_name[:20]}"  # Обрезаем до 20 символов для безопасности
            display_name = "Сообщение Пропуск в Отряд ✅" if btn_name == "Сообщение Пропуск в Отряд ✅" else btn_name
            inline_keyboard.append([InlineKeyboardButton(text=f"{status} {display_name}", callback_data=callback_data)])

    # Добавляем остальные кнопки, не входящие в desired_order
    for btn_name in buttons.keys():
        if btn_name not in desired_order and btn_name != "Статистика и рефералы":
            status = "🟢" if buttons[btn_name].get("active", True) else "🔴"
            callback_data = f"btn_{btn_name}"
            if len(callback_data.encode('utf-8')) > 64:
                callback_data = f"btn_{btn_name[:20]}"  # Обрезаем до 20 символов для безопасности
            inline_keyboard.append([InlineKeyboardButton(text=f"{status} {btn_name}", callback_data=callback_data)])

    # Добавляем инлайн-кнопки в порядке "Навсегда" перед "Месяц"
    inline_button_order = ["join_forever", "join_month"]
    for callback_data in inline_button_order:
        inline_button = next((btn for btn in inline_buttons if btn["callback_data"] == callback_data), None)
        if inline_button:
            status = "🟢" if inline_button.get("active", True) else "🔴"
            if len(f"inline_btn_{callback_data}".encode('utf-8')) > 64:
                logger.warning(f"Пропущена инлайн-кнопка с callback_data: {callback_data} из-за превышения длины")
                continue
            inline_keyboard.append([InlineKeyboardButton(text=f"{status} Реквизиты и цена {inline_button['text']}", callback_data=f"inline_btn_{callback_data}")])

    # Добавляем остальные инлайн-кнопки, если есть
    for inline_btn in inline_buttons:
        if inline_btn["callback_data"] not in inline_button_order:
            status = "🟢" if inline_btn.get("active", True) else "🔴"
            callback_data = inline_btn.get("callback_data", "")
            if not callback_data or len(f"inline_btn_{callback_data}".encode('utf-8')) > 64:
                logger.warning(f"Пропущена инлайн-кнопка с некорректным callback_data: {inline_btn}")
                continue
            inline_keyboard.append([InlineKeyboardButton(text=f"{status} Реквизиты и цена {inline_btn['text']}", callback_data=f"inline_btn_{callback_data}")])

    inline_keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_main")])
    markup = InlineKeyboardMarkup(inline_keyboard=inline_keyboard)

    await state.set_state(AdminStates.choose_button)
    await safe_edit_or_answer(
        message,
        "Выбери кнопку для редактирования (🟢 - активна, 🔴 - неактивна):",
        parse_mode="HTML",
        reply_markup=markup
    )

@router.callback_query(F.data == "edit_buttons", AdminStates.main_menu)
async def handle_edit_buttons(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает нажатие на кнопку "Кнопки" в админ-панели.
    """
    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "back_to_main", StateFilter(AdminStates.choose_button, AdminStates.choose_action))
async def back_to_main_menu(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Возвращает в главное меню админ-панели.
    """
    from .common import get_main_menu_inline
    user_id = callback.from_user.id
    await safe_edit_or_answer(
        callback.message,
        "<b>Выбери раздел</b>",
        parse_mode="HTML",
        reply_markup=await get_main_menu_inline(user_id)
    )
    await state.set_state(AdminStates.main_menu)
    await callback.answer()

@router.callback_query(F.data.startswith("btn_"), AdminStates.choose_button)
async def choose_action(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает выбор кнопки для редактирования, показывает все сообщения кнопки и меню действий в отдельном сообщении.
    """
    btn_name = callback.data.replace("btn_", "")
    buttons = await storage.get_buttons()
    if btn_name not in buttons:
        await safe_edit_or_answer(callback.message, "❌ Кнопка не найдена.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    await state.update_data(button=btn_name)
    await state.set_state(AdminStates.choose_action)

    # Извлекаем сообщения кнопки
    messages = buttons[btn_name].get("messages", [])

    # Отправляем все сообщения кнопки
    if not messages:
        await callback.message.answer("Нет сообщений для этой кнопки.", parse_mode="HTML")
    else:
        for msg in messages:
            try:
                msg_type = msg.get("type")
                caption = msg.get("caption")
                content = msg.get("content")
                entities = [types.MessageEntity(**e) for e in msg.get("entities", [])] if msg.get("entities") else None
                caption_entities = [types.MessageEntity(**e) for e in msg.get("caption_entities", [])] if msg.get("caption_entities") else None
                
                if msg_type == "text":
                    await callback.message.answer(content, entities=entities, disable_web_page_preview=True, parse_mode="HTML")
                elif msg_type == "voice":
                    await callback.message.bot.send_voice(callback.message.chat.id, msg["file_id"], caption=caption, caption_entities=caption_entities, parse_mode="HTML")
                elif msg_type == "video_note":
                    await callback.message.bot.send_video_note(callback.message.chat.id, msg["file_id"])
                    if caption:
                        await callback.message.answer(caption, entities=caption_entities, parse_mode="HTML")
                elif msg_type == "photo":
                    await callback.message.bot.send_photo(callback.message.chat.id, msg["file_id"], caption=caption, caption_entities=caption_entities, parse_mode="HTML")
                elif msg_type == "video":
                    await callback.message.bot.send_video(callback.message.chat.id, msg["file_id"], caption=caption, caption_entities=caption_entities, parse_mode="HTML")
            except Exception as e:
                logger.error(f"Ошибка отправки сообщения для кнопки {btn_name}: {e}")
                await callback.message.answer("❌ Ошибка при отправке сообщения.", parse_mode="HTML")
                continue

    # Формируем информацию о кнопке и меню действий
    display_name = "Сообщение Пропуск в Отряд" if btn_name == "receipt_approve_message" else btn_name
    content = f"Кнопка: <b>{display_name}</b>\nСтатус: <b>{'🟢 Активна' if buttons[btn_name].get('active', True) else '🔴 Неактивна'}</b>\n"
    content += "\n<b>Выбери действие:</b>"

    # Добавляем меню действий вертикально: Редактировать, Добавить, Удалить (если доступно), Назад
    inline_keyboard = [
        [InlineKeyboardButton(text="✏️Редактировать", callback_data="edit_message")],
        [InlineKeyboardButton(text="➕", callback_data="add_message")]
    ]
    if len(messages) != 1:  # Исключаем "Удалить сообщение" если ровно одно сообщение
        inline_keyboard.append([InlineKeyboardButton(text="🗑️ Удалить сообщение", callback_data="delete_message")])
    inline_keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_buttons")])

    await callback.message.answer(
        content,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("inline_btn_"), AdminStates.choose_button)
async def choose_inline_action(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает выбор инлайн-кнопки для редактирования, показывает текст и меню действий.
    """
    callback_data = callback.data.replace("inline_btn_", "")
    inline_buttons = await storage.get_inline_buttons("ВХОД В ОТРЯД СВОБОДЫ🗽")
    inline_button = next((btn for btn in inline_buttons if btn["callback_data"] == callback_data), None)
    
    if not inline_button:
        await safe_edit_or_answer(callback.message, "❌ Инлайн-кнопка не найдена.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    await state.update_data(inline_button_callback=callback_data)
    await state.set_state(AdminStates.choose_action)

    # Извлекаем текст (сообщение) инлайн-кнопки
    button_name = "ВХОД В ОТРЯД СВОБОДЫ🗽"
    inline_message = await storage.get_inline_message(button_name, callback_data)
    content = f"Инлайн-кнопка: <b>{inline_button['text']}</b>\nСтатус: <b>{'🟢 Активна' if inline_button.get('active', True) else '🔴 Неактивна'}</b>\n"
    if not inline_message:
        content += "Нет сообщения."
    else:
        content += f"Сообщение: {inline_message.get('content', 'Без текста')}"

    # Добавляем меню действий внизу
    toggle_text = "🔴 Отключить" if inline_button.get("active", True) else "🟢 Включить"
    inline_keyboard = [
        [
            InlineKeyboardButton(text="✏️ Редактировать сообщение", callback_data="edit_inline_message"),
            InlineKeyboardButton(text=toggle_text, callback_data="toggle_inline_button"),
            InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_buttons")
        ]
    ]
    await safe_edit_or_answer(
        callback.message,
        content + "\n<b>Выбери действие</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )
    await callback.answer()

@router.callback_query(F.data == "back_to_buttons", StateFilter(AdminStates.choose_action))
async def back_to_buttons(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Возвращает к списку кнопок.
    """
    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "add_message", AdminStates.choose_action)
async def start_add_message(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Начинает процесс добавления нового сообщения к кнопке.
    """
    await state.set_state(AdminStates.add_message)
    await safe_edit_or_answer(
        callback.message,
        "Отправь текст, голосовое, кружок, фото или видео для кнопки",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="cancel")]
        ])
    )
    await callback.answer()

@router.message(AdminStates.add_message, F.text | F.voice | F.video_note | F.photo | F.video)
async def process_add_message(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает добавление нового сообщения к кнопке.
    """
    data = {}
    if message.text:
        data["type"] = "text"
        data["content"] = message.text
        data["entities"] = message.entities
    elif message.voice:
        data["type"] = "voice"
        data["file_id"] = message.voice.file_id
        if message.caption:
            data["caption"] = message.caption
            data["caption_entities"] = message.caption_entities
    elif message.video_note:
        data["type"] = "video_note"
        data["file_id"] = message.video_note.file_id
        if message.caption:
            data["caption"] = message.caption
            data["caption_entities"] = message.caption_entities
    elif message.photo:
        data["type"] = "photo"
        data["file_id"] = message.photo[-1].file_id
        if message.caption:
            data["caption"] = message.caption
            data["caption_entities"] = message.caption_entities
    elif message.video:
        data["type"] = "video"
        data["file_id"] = message.video.file_id
        if message.caption:
            data["caption"] = message.caption
            data["caption_entities"] = message.caption_entities

    await state.update_data(message_data=data)
    await show_message_preview(message, state, storage)

async def show_message_preview(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Показывает предпросмотр добавляемого сообщения.
    """
    data = await state.get_data()
    msg_data = data.get("message_data", {})
    msg_type = msg_data.get("type")

    try:
        if msg_type == "text":
            await message.bot.send_message(
                message.chat.id,
                msg_data["content"],
                entities=msg_data.get("entities"),
                disable_web_page_preview=True
            )
        elif msg_type == "voice":
            await message.bot.send_voice(
                message.chat.id,
                msg_data["file_id"],
                caption=msg_data.get("caption"),
                caption_entities=msg_data.get("caption_entities")
            )
        elif msg_type == "video_note":
            await message.bot.send_video_note(message.chat.id, msg_data["file_id"])
            if msg_data.get("caption"):
                await message.bot.send_message(
                    message.chat.id,
                    msg_data["caption"],
                    entities=msg_data.get("caption_entities")
                )
        elif msg_type == "photo":
            await message.bot.send_photo(
                message.chat.id,
                msg_data["file_id"],
                caption=msg_data.get("caption"),
                caption_entities=msg_data.get("caption_entities")
            )
        elif msg_type == "video":
            await message.bot.send_video(
                message.chat.id,
                msg_data["file_id"],
                caption=msg_data.get("caption"),
                caption_entities=msg_data.get("caption_entities")
            )
    except Exception as e:
        logger.error(f"Ошибка предпросмотра сообщения: {e}", exc_info=True)
        await message.answer("❌ Ошибка при показе предпросмотра.")
        await return_to_main_menu(message, state)
        return

    await state.set_state(AdminStates.preview_message)
    inline_keyboard = [[InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_message")]]
    if msg_type != "text":
        inline_keyboard.append([InlineKeyboardButton(text="✏ Добавить/изменить подпись", callback_data="add_caption")])
    inline_keyboard.append([InlineKeyboardButton(text="Отменить", callback_data="cancel")])
    await message.answer(
        "Предпросмотр сообщения. Подтвердить?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )

@router.callback_query(F.data == "confirm_message", AdminStates.preview_message)
async def handle_message_preview(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Подтверждает и сохраняет новое сообщение для кнопки.
    """
    data = await state.get_data()
    button_name = data.get("button")
    msg_data = data.get("message_data", {})
    
    if not msg_data:
        await safe_edit_or_answer(callback.message, "❌ Ошибка: данные сообщения отсутствуют.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    message_data = {"type": msg_data["type"]}
    if msg_data["type"] == "text":
        message_data["content"] = msg_data["content"]
        if msg_data.get("entities"):
            message_data["entities"] = [e.model_dump() for e in msg_data["entities"]]
    else:
        message_data["file_id"] = msg_data["file_id"]
        if msg_data.get("caption"):
            message_data["caption"] = msg_data["caption"]
            if msg_data.get("caption_entities"):
                message_data["caption_entities"] = [e.model_dump() for e in msg_data["caption_entities"]]

    try:
        await storage.add_message_to_button(button_name, message_data)
        await safe_edit_or_answer(
            callback.message,
            f"✅ {msg_data['type'].capitalize()} добавлено {'с подписью' if msg_data.get('caption') else 'без подписи'}.",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Ошибка при добавлении сообщения к кнопке {button_name}: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при добавлении сообщения. Попробуйте позже.",
            parse_mode="HTML"
        )
    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "add_caption", AdminStates.preview_message)
async def start_add_caption(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Начинает процесс добавления подписи к медиа.
    """
    await state.set_state(AdminStates.add_caption)
    await safe_edit_or_answer(
        callback.message,
        "Отправь подпись для медиа:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="cancel")]
        ])
    )
    await callback.answer()

@router.message(AdminStates.add_caption, F.text)
async def add_media_caption(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Добавляет подпись к медиа-сообщению.
    """
    data = await state.get_data()
    msg_data = data.get("message_data", {})
    msg_data["caption"] = message.text
    msg_data["caption_entities"] = message.entities
    await state.update_data(message_data=msg_data)
    await show_message_preview(message, state, storage)

@router.callback_query(F.data == "edit_message", AdminStates.choose_action)
async def start_edit_message(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Начинает процесс редактирования сообщения кнопки.
    """
    data = await state.get_data()
    button_name = data["button"]
    buttons = await storage.get_buttons()
    messages = buttons.get(button_name, {}).get("messages", [])

    if not messages:
        await safe_edit_or_answer(
            callback.message,
            f"Нет сообщений для кнопки <b>{button_name}</b>.",
            parse_mode="HTML"
        )
        await show_button_list(callback.message, state, storage)
        return

    text = f"Сообщения для кнопки <b>{button_name}</b>:\n"
    inline_keyboard = []
    for i, msg in enumerate(messages):
        msg_type = msg.get("type")
        content = msg.get("content", "Без текста") if msg_type == "text" else f"{msg_type.capitalize()} (ID: {msg.get('file_id', 'N/A')})"
        caption = msg.get("caption", "")
        if caption:
            content += f"\nПодпись: {caption[:50]}{'...' if len(caption) > 50 else ''}"
        text += f"{i + 1}. {content}\n"
        inline_keyboard.append([InlineKeyboardButton(text=f"Редактировать #{i + 1}", callback_data=f"edit_msg_{i}")])
    inline_keyboard.append([InlineKeyboardButton(text="Отменить", callback_data="cancel")])

    await state.set_state(AdminStates.edit_message)
    await safe_edit_or_answer(
        callback.message,
        text + "\nВыбери сообщение для редактирования:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("edit_msg_"), AdminStates.edit_message)
async def process_edit_message_selection(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает выбор сообщения для редактирования.
    """
    index = int(callback.data.replace("edit_msg_", ""))
    data = await state.get_data()
    button_name = data["button"]
    buttons = await storage.get_buttons()
    messages = buttons.get(button_name, {}).get("messages", [])

    if 0 <= index < len(messages):
        await state.update_data(message_index=index)
        await state.set_state(AdminStates.edit_message)
        await safe_edit_or_answer(
            callback.message,
            "Отправь новый текст, голосовое, кружок, фото или видео для замены сообщения.\n"
            "Стилизуй текст прямо в Telegram (жирный, курсив, ссылки и т.д.).",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Отменить", callback_data="cancel")]
            ])
        )
    else:
        await safe_edit_or_answer(callback.message, "❌ Неверный номер сообщения.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.message(AdminStates.edit_message, F.text | F.voice | F.video_note | F.photo | F.video)
async def process_edit_message(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает новое сообщение для замены существующего.
    """
    data = await state.get_data()
    button_name = data.get("button")
    message_index = data.get("message_index")

    if message_index is None:
        await message.answer("❌ Ошибка: сообщение не выбрано.")
        await show_button_list(message, state, storage)
        return

    msg_data = {}
    if message.text:
        msg_data["type"] = "text"
        msg_data["content"] = message.text
        msg_data["entities"] = message.entities
    elif message.voice:
        msg_data["type"] = "voice"
        msg_data["file_id"] = message.voice.file_id
        if message.caption:
            msg_data["caption"] = message.caption
            msg_data["caption_entities"] = message.caption_entities
    elif message.video_note:
        msg_data["type"] = "video_note"
        msg_data["file_id"] = message.video_note.file_id
        if message.caption:
            msg_data["caption"] = message.caption
            data["caption_entities"] = message.caption_entities
    elif message.photo:
        msg_data["type"] = "photo"
        msg_data["file_id"] = message.photo[-1].file_id
        if message.caption:
            msg_data["caption"] = message.caption
            msg_data["caption_entities"] = message.caption_entities
    elif message.video:
        msg_data["type"] = "video"
        msg_data["file_id"] = message.video.file_id
        if message.caption:
            msg_data["caption"] = message.caption
            msg_data["caption_entities"] = message.caption_entities

    await state.update_data(message_data=msg_data)
    await show_edited_message_preview(message, state, storage)

async def show_edited_message_preview(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Показывает предпросмотр отредактированного сообщения.
    """
    data = await state.get_data()
    msg_data = data.get("message_data", {})
    msg_type = msg_data.get("type")

    try:
        if msg_type == "text":
            await message.bot.send_message(
                message.chat.id,
                msg_data["content"],
                entities=msg_data.get("entities"),
                disable_web_page_preview=True
            )
        elif msg_type == "voice":
            await message.bot.send_voice(
                message.chat.id,
                msg_data["file_id"],
                caption=msg_data.get("caption"),
                caption_entities=msg_data.get("caption_entities")
            )
        elif msg_type == "video_note":
            await message.bot.send_video_note(message.chat.id, msg_data["file_id"])
            if msg_data.get("caption"):
                await message.bot.send_message(
                    message.chat.id,
                    msg_data["caption"],
                    entities=msg_data.get("caption_entities")
                )
        elif msg_type == "photo":
            await message.bot.send_photo(
                message.chat.id,
                msg_data["file_id"],
                caption=msg_data["caption"],
                caption_entities=msg_data.get("caption_entities")
            )
        elif msg_type == "video":
            await message.bot.send_video(
                message.chat.id,
                msg_data["file_id"],
                caption=msg_data["caption"],
                caption_entities=msg_data.get("caption_entities")
            )
    except Exception as e:
        logger.error(f"Ошибка предпросмотра отредактированного сообщения: {e}", exc_info=True)
        await message.answer("❌ Ошибка при показе предпросмотра.")
        await return_to_main_menu(message, state)
        return

    await state.set_state(AdminStates.preview_edited_message)
    inline_keyboard = [[InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_edited_message")]]
    if msg_type != "text":
        inline_keyboard.append([InlineKeyboardButton(text="✏ Добавить/изменить подпись", callback_data="add_caption")])
    inline_keyboard.append([InlineKeyboardButton(text="Отменить", callback_data="cancel")])
    await message.answer(
        "Предпросмотр отредактированного сообщения. Подтвердить?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )

@router.callback_query(F.data == "confirm_edited_message", AdminStates.preview_edited_message)
async def confirm_edited_message(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Подтверждает и сохраняет отредактированное сообщение.
    """
    data = await state.get_data()
    button_name = data.get("button")
    message_index = data.get("message_index")
    msg_data = data.get("message_data", {})

    if not msg_data or message_index is None:
        await safe_edit_or_answer(callback.message, "❌ Ошибка: данные сообщения или индекс отсутствуют.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    message_data = {"type": msg_data["type"]}
    if msg_data["type"] == "text":
        message_data["content"] = msg_data["content"]
        if msg_data.get("entities"):
            message_data["entities"] = [e.model_dump() for e in msg_data["entities"]]
    else:
        message_data["file_id"] = msg_data["file_id"]
        if msg_data.get("caption"):
            message_data["caption"] = msg_data["caption"]
            if msg_data.get("caption_entities"):
                message_data["caption_entities"] = [e.model_dump() for e in msg_data["caption_entities"]]

    try:
        buttons = await storage.get_buttons()
        button_data = buttons.get(button_name, {})
        messages = button_data.get("messages", [])
        if 0 <= message_index < len(messages):
            messages[message_index] = message_data
            button_data["messages"] = messages
            await storage.update_button(button_name, button_data)
            await safe_edit_or_answer(
                callback.message,
                f"✅ Сообщение {msg_data['type'].capitalize()} обновлено {'с подписью' if msg_data.get('caption') else 'без подписи'}.",
                parse_mode="HTML"
            )
        else:
            await safe_edit_or_answer(callback.message, "❌ Неверный индекс сообщения.", parse_mode="HTML")
    except Exception as e:
        logger.error(f"Ошибка при обновлении сообщения для кнопки {button_name}: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при обновлении сообщения. Попробуйте позже.",
            parse_mode="HTML"
        )

    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "add_caption", AdminStates.preview_edited_message)
async def start_add_caption_for_edited_message(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Начинает добавление подписи для отредактированного медиа.
    """
    await state.set_state(AdminStates.add_caption)
    await safe_edit_or_answer(
        callback.message,
        "Отправь подпись для медиа:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="cancel")]
        ])
    )
    await callback.answer()

@router.message(AdminStates.add_caption, F.text)
async def add_caption_for_edited_message(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Добавляет подпись к отредактированному медиа.
    """
    data = await state.get_data()
    msg_data = data.get("message_data", {})
    msg_data["caption"] = message.text
    msg_data["caption_entities"] = message.entities
    await state.update_data(message_data=msg_data)
    await show_edited_message_preview(message, state, storage)

@router.callback_query(F.data == "delete_message", AdminStates.choose_action)
async def start_delete_message(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Начинает процесс удаления сообщения из кнопки.
    """
    data = await state.get_data()
    button_name = data["button"]
    buttons = await storage.get_buttons()
    messages = buttons.get(button_name, {}).get("messages", [])

    if not messages:
        await safe_edit_or_answer(
            callback.message,
            f"Нет сообщений для кнопки <b>{button_name}</b>.",
            parse_mode="HTML"
        )
        await show_button_list(callback.message, state, storage)
        return

    text = f"Сообщения для кнопки <b>{button_name}</b>:\n"
    inline_keyboard = []
    for i, msg in enumerate(messages):
        msg_type = msg.get("type")
        content = msg.get("content", "Без текста") if msg_type == "text" else f"{msg_type.capitalize()} (ID: {msg.get('file_id', 'N/A')})"
        caption = msg.get("caption", "")
        if caption:
            content += f"\nПодпись: {caption[:50]}{'...' if len(caption) > 50 else ''}"
        text += f"{i + 1}. {content}\n"
        inline_keyboard.append([InlineKeyboardButton(text=f"Удалить #{i + 1}", callback_data=f"delete_msg_{i}")])
    inline_keyboard.append([InlineKeyboardButton(text="Отменить", callback_data="cancel")])

    await state.set_state(AdminStates.delete_message)
    await safe_edit_or_answer(
        callback.message,
        text + "\nВыбери сообщение для удаления:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("delete_msg_"), AdminStates.delete_message)
async def process_delete_message(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Подтверждает и удаляет выбранное сообщение.
    """
    index = int(callback.data.replace("delete_msg_", ""))
    data = await state.get_data()
    button_name = data["button"]
    buttons = await storage.get_buttons()
    messages = buttons.get(button_name, {}).get("messages", [])

    if 0 <= index < len(messages):
        try:
            await storage.remove_message_from_button(button_name, index)
            await safe_edit_or_answer(
                callback.message,
                f"✅ Сообщение #{index + 1} удалено из кнопки <b>{button_name}</b>.",
                parse_mode="HTML"
            )
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения #{index} из кнопки {button_name}: {e}", exc_info=True)
            await safe_edit_or_answer(
                callback.message,
                "❌ Ошибка при удалении сообщения. Попробуйте позже.",
                parse_mode="HTML"
            )
    else:
        await safe_edit_or_answer(callback.message, "❌ Неверный номер сообщения.", parse_mode="HTML")
    
    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "edit_inline_message", AdminStates.choose_action)
async def start_edit_inline_message(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Начинает процесс редактирования сообщения инлайн-кнопки.
    """
    data = await state.get_data()
    callback_data = data.get("inline_button_callback")
    button_name = "ВХОД В ОТРЯД СВОБОДЫ🗽"
    
    inline_buttons = await storage.get_inline_buttons(button_name)
    inline_button = next((btn for btn in inline_buttons if btn["callback_data"] == callback_data), None)
    
    if not inline_button:
        await safe_edit_or_answer(callback.message, "❌ Инлайн-кнопка не найдена.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    await state.set_state(AdminStates.update_inline_message)
    await safe_edit_or_answer(
        callback.message,
        f"Отправь новое сообщение для инлайн-кнопки <b>{inline_button['text']}</b>.\n"
        "Можно отправить текст с форматированием (жирный, курсив, ссылки).",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="cancel")]
        ])
    )
    await callback.answer()

@router.message(AdminStates.update_inline_message, F.text)
async def process_edit_inline_message(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает новое сообщение для инлайн-кнопки.
    """
    data = await state.get_data()
    callback_data = data.get("inline_button_callback")
    button_name = "ВХОД В ОТРЯД СВОБОДЫ🗽"

    msg_data = {
        "type": "text",
        "content": message.text,
        "entities": [e.model_dump() for e in message.entities] if message.entities else []
    }

    await state.update_data(inline_message_data=msg_data)
    await show_inline_message_preview(message, state, storage)

async def show_inline_message_preview(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Показывает предпросмотр сообщения для инлайн-кнопки.
    """
    data = await state.get_data()
    msg_data = data.get("inline_message_data", {})
    msg_type = msg_data.get("type")

    try:
        if msg_type == "text":
            await message.bot.send_message(
                message.chat.id,
                msg_data["content"],
                entities=[types.MessageEntity(**e) for e in msg_data.get("entities", [])],
                disable_web_page_preview=True
            )
    except Exception as e:
        logger.error(f"Ошибка предпросмотра сообщения инлайн-кнопки: {e}", exc_info=True)
        await message.answer("❌ Ошибка при показе предпросмотра.")
        await return_to_main_menu(message, state)
        return

    await state.set_state(AdminStates.preview_inline_message)
    inline_keyboard = [
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_inline_message")],
        [InlineKeyboardButton(text="Отменить", callback_data="cancel")]
    ]
    await message.answer(
        "Предпросмотр сообщения для инлайн-кнопки. Подтвердить?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )

@router.callback_query(F.data == "confirm_inline_message", AdminStates.preview_inline_message)
async def confirm_inline_message(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Подтверждает и сохраняет новое сообщение для инлайн-кнопки.
    """
    data = await state.get_data()
    callback_data = data.get("inline_button_callback")
    msg_data = data.get("inline_message_data", {})
    button_name = "ВХОД В ОТРЯД СВОБОДЫ🗽"

    if not msg_data:
        await safe_edit_or_answer(callback.message, "❌ Ошибка: данные сообщения отсутствуют.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    try:
        await storage.update_inline_message(button_name, callback_data, msg_data)
        await safe_edit_or_answer(
            callback.message,
            f"✅ Сообщение для инлайн-кнопки обновлено.",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Ошибка при обновлении сообщения инлайн-кнопки: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при обновлении сообщения. Попробуйте позже.",
            parse_mode="HTML"
        )
    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "toggle_inline_button", AdminStates.choose_action)
async def toggle_inline_button(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Переключает состояние активности инлайн-кнопки.
    """
    data = await state.get_data()
    callback_data = data.get("inline_button_callback")
    button_name = "ВХОД В ОТРЯД СВОБОДЫ🗽"
    
    buttons = await storage.get_buttons()
    inline_buttons = await storage.get_inline_buttons(button_name)
    inline_button = next((btn for btn in inline_buttons if btn["callback_data"] == callback_data), None)
    
    if not inline_button:
        await safe_edit_or_answer(callback.message, "❌ Инлайн-кнопка не найдена.", parse_mode="HTML")
        await show_button_list(callback.message, state, storage)
        return

    try:
        current_status = inline_button.get("active", True)
        inline_button["active"] = not current_status
        button_data = buttons.get(button_name, {})
        button_data["inline_buttons"] = inline_buttons
        await storage.update_button(button_name, button_data)
        status_text = "включена" if not current_status else "отключена"
        await safe_edit_or_answer(
            callback.message,
            f"✅ Инлайн-кнопка <b>{inline_button['text']}</b> {status_text}.",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Ошибка при переключении статуса инлайн-кнопки: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при переключении статуса инлайн-кнопки. Попробуйте позже.",
            parse_mode="HTML"
        )
    await show_button_list(callback.message, state, storage)
    await callback.answer()

@router.callback_query(F.data == "cancel", StateFilter(*[
    AdminStates.add_message, AdminStates.preview_message, AdminStates.edit_message, 
    AdminStates.delete_message, AdminStates.update_inline_message, AdminStates.preview_inline_message,
    AdminStates.add_caption, AdminStates.preview_edited_message
]))
async def cancel_action(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает отмену действия для всех состояний, связанных с кнопками.
    """
    current_state = await state.get_state()
    logger.debug(f"Cancel action triggered in state: {current_state}")
    
    # States that should return to the button list
    button_related_states = [
        AdminStates.add_message.state,
        AdminStates.edit_message.state,
        AdminStates.delete_message.state,
        AdminStates.update_inline_message.state,
        AdminStates.preview_inline_message.state,
        AdminStates.add_caption.state,
        AdminStates.preview_message.state,
        AdminStates.preview_edited_message.state
    ]
    
    if current_state in button_related_states:
        await show_button_list(callback.message, state, storage)
    else:
        await return_to_main_menu(callback.message, state)
    
    await callback.answer()