from aiogram import Router, types, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import StateFilter
from .common import safe_edit_or_answer, return_to_main_menu, is_admin
from .states import AdminStates
from utils.storage import Storage
import logging
import time

router = Router()
logger = logging.getLogger(__name__)

# Duration for monthly subscription in seconds (30 days)
MONTHLY_SUBSCRIPTION_DURATION = 30 * 24 * 3600

@router.callback_query(F.data == "check_receipts", StateFilter(AdminStates.main_menu))
async def handle_check_receipts(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка доступа к проверке чеков не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return

    try:
        receipts = [receipt for receipt in await storage.get_receipts() if receipt.get("status") not in ["approved", "rejected"]]
        if not receipts:
            await safe_edit_or_answer(callback.message, "Чеков нет", parse_mode="HTML")
            await return_to_main_menu(callback.message, state)
            return

        text = "🔍 <b>Список непроверенных чеков</b>\n\n"
        inline_keyboard = []
        for i, receipt in enumerate(receipts):
            user_id = receipt["user_id"]
            username = await storage.get_username(user_id) or f"ID {user_id}"
            file_id = receipt["file_id"]
            subscription_type = receipt["subscription_type"] or "Не указан"
            text += f"{i + 1} чек. Пользователь: @{username}, Тип: {subscription_type}\n"
            inline_keyboard.append([InlineKeyboardButton(text=f"Проверить {i + 1} чек", callback_data=f"check_receipt_{i}")])
        inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")])

        await state.set_state(AdminStates.check_receipts)
        await safe_edit_or_answer(
            callback.message,
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
        )
        await callback.answer()

    except Exception as e:
        logger.error(f"Ошибка при получении списка чеков: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при загрузке списка чеков. Попробуйте позже.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
            ])
        )
        await callback.answer()

@router.callback_query(F.data.startswith("check_receipt_"), StateFilter(AdminStates.check_receipts))
async def process_check_receipt(callback: types.CallbackQuery, state: FSMContext, storage: Storage, bot: Bot) -> None:
    index = int(callback.data.replace("check_receipt_", ""))
    receipts = [receipt for receipt in await storage.get_receipts() if receipt.get("status") not in ["approved", "rejected"]]
    if 0 <= index < len(receipts):
        receipt = receipts[index]
        file_id = receipt["file_id"]
        file_type = receipt["type"]

        inline_keyboard = [
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"approve_receipt_{index}"),
                InlineKeyboardButton(text="Скип", callback_data=f"reject_receipt_{index}")
            ],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_receipts")]
        ]

        if file_type == "photo":
            await bot.send_photo(
                callback.from_user.id,
                file_id,
                caption=f"Чек {index + 1} для проверки.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
            )
        elif file_type == "document":
            await bot.send_document(
                callback.from_user.id,
                file_id,
                caption=f"Чек {index + 1} для проверки.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
            )

        await safe_edit_or_answer(
            callback.message,
            f"Чек {index + 1} отправлен для просмотра.",
            parse_mode="HTML",
            reply_markup=None
        )
        await state.set_state(AdminStates.process_receipt)
    else:
        await safe_edit_or_answer(callback.message, "❌ Неверный номер чека.", parse_mode="HTML")
        await handle_check_receipts(callback, state, storage)
    await callback.answer()

@router.callback_query(F.data.startswith("approve_receipt_"), StateFilter(AdminStates.process_receipt))
async def approve_receipt(callback: types.CallbackQuery, state: FSMContext, storage: Storage, bot: Bot) -> None:
    """
    Обрабатывает одобрение чека и устанавливает время окончания подписки.
    """
    # Handle both index-based and file_id-based callback data
    if callback.data.startswith("approve_receipt_file_"):
        file_id = callback.data.replace("approve_receipt_file_", "")
        receipts = [receipt for receipt in await storage.get_receipts() if receipt.get("status") not in ["approved", "rejected"]]
        receipt = next((r for r in receipts if r["file_id"] == file_id), None)
        if not receipt:
            await safe_edit_or_answer(callback.message, "❌ Чек не найден или уже обработан.", parse_mode="HTML")
            await callback.answer()
            return
    else:
        index = int(callback.data.replace("approve_receipt_", ""))
        receipts = [receipt for receipt in await storage.get_receipts() if receipt.get("status") not in ["approved", "rejected"]]
        if 0 <= index < len(receipts):
            receipt = receipts[index]
        else:
            await safe_edit_or_answer(callback.message, "❌ Неверный номер чека.", parse_mode="HTML")
            await callback.answer()
            return

    user_id = receipt["user_id"]
    file_id = receipt["file_id"]
    username = await storage.get_username(user_id) or f"ID {user_id}"
    subscription_type = receipt["subscription_type"] or "Не указан"

    # Update receipt status
    await storage.update_receipt_status(user_id, file_id, "approved")

    # Set subscription expiry based on subscription type
    current_time = time.time()
    if subscription_type == "Месячная":
        expires_at = current_time + MONTHLY_SUBSCRIPTION_DURATION
    elif subscription_type == "Пожизненная":
        expires_at = None
    else:
        expires_at = None
        logger.warning(f"Неизвестный тип подписки '{subscription_type}' для пользователя {user_id}")

    # Проверяем существование пользователя и устанавливаем expires_at
    users = await storage.get_users()
    if str(user_id) not in users:
        logger.error(f"Пользователь {user_id} не найден в базе данных при одобрении чека")
        await storage.add_user(user_id, username)  # Добавляем пользователя, если его нет
        logger.info(f"Создан новый пользователь {user_id} с именем {username}")

    try:
        success = await storage.set_subscription_expiry(user_id, expires_at)
        if success:
            logger.info(f"Установлено время истечения подписки {expires_at} для пользователя {user_id} (Тип: {subscription_type})")
        else:
            logger.error(f"Не удалось установить время истечения подписки для пользователя {user_id}")
            await safe_edit_or_answer(
                callback.message,
                f"❌ Ошибка при установке подписки для @{username}. Пожалуйста, проверьте пользователя.",
                parse_mode="HTML"
            )
            await callback.answer()
            return
    except Exception as e:
        logger.error(f"Ошибка при установке времени истечения подписки для пользователя {user_id}: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            f"❌ Ошибка при установке подписки для @{username}. Попробуйте позже.",
            parse_mode="HTML"
        )
        await callback.answer()
        return

    # Send approval notification to user using messages from buttons
    buttons = await storage.get_buttons()
    approve_messages = buttons.get("receipt_approve_message", {}).get("messages", [])
    for msg in approve_messages:
        try:
            msg_type = msg.get("type")
            caption = msg.get("caption")
            content = msg.get("content")
            entities = [types.MessageEntity(**e) for e in msg.get("entities", [])] if msg.get("entities") else None
            caption_entities = [types.MessageEntity(**e) for e in msg.get("caption_entities", [])] if msg.get("caption_entities") else None
                
            if msg_type == "text":
                await bot.send_message(user_id, content, entities=entities, disable_web_page_preview=True, parse_mode="HTML")
            elif msg_type == "voice":
                    await bot.send_voice(user_id, msg["file_id"], caption=caption, caption_entities=caption_entities, parse_mode="HTML")
            elif msg_type == "video_note":
                await bot.send_video_note(user_id, msg["file_id"])
                if caption:
                    await bot.send_message(user_id, caption, entities=caption_entities, parse_mode="HTML")
            elif msg_type == "photo":
                await bot.send_photo(user_id, msg["file_id"], caption=caption, caption_entities=caption_entities, parse_mode="HTML")
            elif msg_type == "video":
                await bot.send_video(user_id, msg["file_id"], caption=caption, caption_entities=caption_entities, parse_mode="HTML")
        except Exception as e:
                logger.error(f"Ошибка отправки сообщения одобрения для пользователя {user_id}: {e}")
                continue

    # Handle referral payout if applicable
    users = await storage.get_users()
    user = users.get(str(user_id), {})
    parent_id = user.get("parent_id")
    if parent_id:
        referrer = users.get(parent_id, {})
        if referrer.get("is_referral_active", False):
            buttons = await storage.get_buttons()
            payout_per_sub = buttons.get("Статистика и рефералы", {}).get("payout_per_sub", 100)
            try:
                referrer_username = referrer.get("username") or f"ID {parent_id}"
                await bot.send_message(
                    int(parent_id),
                    f"🎉 Ваш реферал оформил подписку ({subscription_type})!\n"
                    f"Вам начислено <b>{payout_per_sub} руб.</b> к выплате.",
                    parse_mode="HTML"
                )
                logger.info(f"Уведомление о подписке отправлено рефереру {parent_id} для пользователя {user_id}")
            except Exception as e:
                logger.error(f"Ошибка отправки уведомления рефереру {parent_id}: {e}")

    await safe_edit_or_answer(
        callback.message,
        f"✅ Чек одобрен. Пользователь: @{username}",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_receipts")]
        ])
    )
    await state.set_state(AdminStates.process_receipt)
    await callback.answer()

@router.callback_query(F.data.startswith("reject_receipt_"), StateFilter(AdminStates.process_receipt))
async def reject_receipt(callback: types.CallbackQuery, state: FSMContext, storage: Storage, bot: Bot) -> None:
    """
    Обрабатывает отклоцнение чека.
    """
    # Handle both index-based and file_id-based callback data
    if callback.data.startswith("reject_receipt_file_"):
        file_id = callback.data.replace("reject_receipt_file_", "")
        receipts = [receipt for receipt in await storage.get_receipts() if receipt.get("status") not in ["approved", "rejected"]]
        receipt = next((r for r in receipts if r["file_id"] == file_id), None)
        if not receipt:
            await safe_edit_or_answer(callback.message, "❌ Чек не найден или уже обработан.", parse_mode="HTML")
            await callback.answer()
            return
    else:
        index = int(callback.data.replace("reject_receipt_", ""))
        receipts = [receipt for receipt in await storage.get_receipts() if receipt.get("status") not in ["approved", "rejected"]]
        if 0 <= index < len(receipts):
            receipt = receipts[index]
        else:
            await safe_edit_or_answer(callback.message, "❌ Неверный номер чека.", parse_mode="HTML")
            await callback.answer()
            return

    user_id = receipt["user_id"]
    file_id = receipt["file_id"]
    username = await storage.get_username(user_id) or f"ID {user_id}"
    subscription_type = receipt["subscription_type"] or "Не указан"

    await storage.update_receipt_status(user_id, file_id, "rejected")

    # Hardcoded rejection message
    reject_message = "<b>Ваш чек отклонен</b>"
    try:
        await bot.send_message(
            user_id,
            reject_message,
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Ошибка отправки уведомления об отклонении пользователю {user_id}: {e}")

    await safe_edit_or_answer(
        callback.message,
        f"❌ Чек отклонён. Пользователь: @{username}",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_receipts")]
        ])
    )
    await state.set_state(AdminStates.process_receipt)
    await callback.answer()

@router.callback_query(F.data == "back_to_receipts", StateFilter(AdminStates.process_receipt))
async def back_to_receipts(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    logger.debug(f"Back to receipts callback triggered for message {callback.message.message_id}")
    await handle_check_receipts(callback, state, storage)
    await callback.answer()

@router.callback_query(F.data == "back_to_main", StateFilter(AdminStates.check_receipts, AdminStates.process_receipt))
async def back_to_main_menu(callback: types.CallbackQuery, state: FSMContext) -> None:
    from .common import get_main_menu_inline
    await safe_edit_or_answer(
        callback.message,
        "👑 <b>Админ-панель</b>\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=await get_main_menu_inline(callback.from_user.id)
    )
    await state.set_state(AdminStates.main_menu)
    await callback.answer()

@router.callback_query(F.data.in_(["join_month_approve", "join_forever_approve", "join_month_reject", "join_forever_reject"]))
async def handle_receipt_action(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    callback_data = callback.data
    button_name = "receipt_actions"
    message_data = await storage.get_inline_message(button_name, callback_data)

    if message_data:
        content = message_data.get("content", "Сообщение не настроено.")
        entities = [types.MessageEntity(**e) for e in message_data.get("entities", [])] if message_data.get("entities") else None
        await callback.message.answer(content, entities=entities, disable_web_page_preview=True)
    else:
        await callback.message.answer("Сообщение для этой акции не настроено.")
    await callback.answer()