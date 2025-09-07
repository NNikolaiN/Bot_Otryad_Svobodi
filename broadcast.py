from aiogram import Router, types, Bot, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from .common import safe_edit_or_answer, return_to_main_menu, is_admin
from .states import AdminStates
from utils.storage import Storage
import logging
import asyncio
from typing import Dict

router = Router()
logger = logging.getLogger(__name__)

@router.callback_query(F.data == "broadcast", StateFilter(AdminStates.main_menu))
async def handle_broadcast(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """Обработчик для запуска процесса создания рассылки."""
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка доступа к рассылке не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return
    await state.set_state(AdminStates.add_broadcast_text)
    try:
        await safe_edit_or_answer(
            callback.message,
            "Введите текст для рассылки или отправьте медиа (текст, фото, видео, голосовое, кружок)",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_broadcast")]
            ])
        )
        await callback.answer()
    except Exception as e:
        logger.error(f"Ошибка при отправке сообщения для рассылки: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при создании рассылки. Попробуйте снова.",
            parse_mode="HTML"
        )
        await return_to_main_menu(callback.message, state)

@router.message(AdminStates.add_broadcast_text, F.text | F.photo | F.video | F.voice | F.video_note)
async def process_broadcast_message(message: types.Message, state: FSMContext, storage: Storage, bot: Bot) -> None:
    """Обработчик для получения текста или медиа и автоматической отправки рассылки."""
    broadcast_data: Dict = {}
    if message.text:
        broadcast_data["type"] = "text"
        broadcast_data["content"] = message.text
        broadcast_data["entities"] = message.entities
    elif message.photo:
        broadcast_data["type"] = "photo"
        broadcast_data["file_id"] = message.photo[-1].file_id
        broadcast_data["caption"] = message.caption or ""
        broadcast_data["caption_entities"] = message.caption_entities or []
    elif message.video:
        broadcast_data["type"] = "video"
        broadcast_data["file_id"] = message.video.file_id
        broadcast_data["caption"] = message.caption or ""
        broadcast_data["caption_entities"] = message.caption_entities or []
    elif message.voice:
        broadcast_data["type"] = "voice"
        broadcast_data["file_id"] = message.voice.file_id
        broadcast_data["caption"] = message.caption or ""
        broadcast_data["caption_entities"] = message.caption_entities or []
    elif message.video_note:
        broadcast_data["type"] = "video_note"
        broadcast_data["file_id"] = message.video_note.file_id
        broadcast_data["caption"] = message.caption or ""
        broadcast_data["caption_entities"] = message.caption_entities or []
    await state.update_data(broadcast_data=broadcast_data)

    inline_keyboard = [
        [InlineKeyboardButton(text="✅ Отправить", callback_data="send_broadcast")]
    ]
    if broadcast_data["type"] != "text":
        inline_keyboard.append([InlineKeyboardButton(text="✏ Добавить подпись", callback_data="add_broadcast_caption")])

    await safe_edit_or_answer(
        message,
        "Готово к отправке. Вы можете добавить подпись или сразу отправить.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )

@router.callback_query(F.data == "send_broadcast")
async def send_broadcast(callback: types.CallbackQuery, state: FSMContext, storage: Storage, bot: Bot) -> None:
    """Отправляет рассылку."""
    logger.info("Начало рассылки")
    data = await state.get_data()
    broadcast_data: Dict = data.get("broadcast_data", {})
    if not broadcast_data:
        await safe_edit_or_answer(callback.message, "❌ Ошибка: данные рассылки отсутствуют.", parse_mode="HTML")
        await return_to_main_menu(callback.message, state)
        return

    try:
        users = await storage.get_users()
        logger.info(f"Найдено пользователей для рассылки: {len(users)}")
        if not users:
            await safe_edit_or_answer(callback.message, "❌ Нет пользователей для рассылки.", parse_mode="HTML")
            await return_to_main_menu(callback.message, state)
            return

        success_count = 0
        for user_id, user_data in users.items():
            try:
                if broadcast_data["type"] == "text":
                    await bot.send_message(
                        int(user_id),
                        broadcast_data["content"],
                        entities=broadcast_data.get("entities"),
                        disable_web_page_preview=True
                    )
                elif broadcast_data["type"] == "photo":
                    await bot.send_photo(
                        int(user_id),
                        broadcast_data["file_id"],
                        caption=broadcast_data.get("caption"),
                        caption_entities=broadcast_data.get("caption_entities")
                    )
                elif broadcast_data["type"] == "video":
                    await bot.send_video(
                        int(user_id),
                        broadcast_data["file_id"],
                        caption=broadcast_data.get("caption"),
                        caption_entities=broadcast_data.get("caption_entities")
                    )
                elif broadcast_data["type"] == "voice":
                    await bot.send_voice(
                        int(user_id),
                        broadcast_data["file_id"],
                        caption=broadcast_data.get("caption"),
                        caption_entities=broadcast_data.get("caption_entities")
                    )
                elif broadcast_data["type"] == "video_note":
                    await bot.send_video_note(
                        int(user_id),
                        broadcast_data["file_id"]
                    )
                    if broadcast_data.get("caption"):
                        await bot.send_message(
                            int(user_id),
                            broadcast_data["caption"],
                            entities=broadcast_data.get("caption_entities")
                        )
                success_count += 1
                logger.info(f"Сообщение отправлено пользователю {user_id}")
                await asyncio.sleep(0.05)  # Задержка для избежания rate limits
            except Exception as e:
                logger.warning(f"Ошибка отправки пользователю {user_id}: {e}")
        await safe_edit_or_answer(
            callback.message,
            f"✅ Рассылка завершена: отправлено {success_count} из {len(users)} пользователям.",
            parse_mode="HTML"
        )
        await return_to_main_menu(callback.message, state)
    except Exception as e:
        logger.error(f"Ошибка при отправке рассылки: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при отправке рассылки. Проверьте логи.",
            parse_mode="HTML"
        )
        await return_to_main_menu(callback.message, state)
    await callback.answer()

@router.callback_query(F.data == "add_broadcast_caption")
async def add_broadcast_caption(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Запрашивает подпись для медиа."""
    await state.set_state(AdminStates.add_broadcast_caption)
    await safe_edit_or_answer(
        callback.message,
        "Отправьте подпись для медиа:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_broadcast")]
        ])
    )
    await callback.answer()

@router.message(AdminStates.add_broadcast_caption, F.text)
async def process_broadcast_caption(message: types.Message, state: FSMContext, storage: Storage, bot: Bot) -> None:
    """Обрабатывает подпись для медиа и запускает рассылку."""
    data = await state.get_data()
    broadcast_data: Dict = data.get("broadcast_data", {})
    if broadcast_data.get("type") in ["photo", "video", "voice", "video_note"]:
        broadcast_data["caption"] = message.text
        broadcast_data["caption_entities"] = message.entities or []
        await state.update_data(broadcast_data=broadcast_data)

        try:
            users = await storage.get_users()
            logger.info(f"Найдено пользователей для рассылки: {len(users)}")
            if not users:
                await safe_edit_or_answer(message, "❌ Нет пользователей для рассылки.", parse_mode="HTML")
                await return_to_main_menu(message, state)
                return

            success_count = 0
            for user_id, user_data in users.items():
                try:
                    if broadcast_data["type"] == "text":
                        await bot.send_message(
                            int(user_id),
                            broadcast_data["content"],
                            entities=broadcast_data.get("entities"),
                            disable_web_page_preview=True
                        )
                    elif broadcast_data["type"] == "photo":
                        await bot.send_photo(
                            int(user_id),
                            broadcast_data["file_id"],
                            caption=broadcast_data.get("caption"),
                            caption_entities=broadcast_data.get("caption_entities")
                        )
                    elif broadcast_data["type"] == "video":
                        await bot.send_video(
                            int(user_id),
                            broadcast_data["file_id"],
                            caption=broadcast_data.get("caption"),
                            caption_entities=broadcast_data.get("caption_entities")
                        )
                    elif broadcast_data["type"] == "voice":
                        await bot.send_voice(
                            int(user_id),
                            broadcast_data["file_id"],
                            caption=broadcast_data.get("caption"),
                            caption_entities=broadcast_data.get("caption_entities")
                        )
                    elif broadcast_data["type"] == "video_note":
                        await bot.send_video_note(
                            int(user_id),
                            broadcast_data["file_id"]
                        )
                        if broadcast_data.get("caption"):
                            await bot.send_message(
                                int(user_id),
                                broadcast_data["caption"],
                                entities=broadcast_data.get("caption_entities")
                            )
                    success_count += 1
                    logger.info(f"Сообщение отправлено пользователю {user_id}")
                    await asyncio.sleep(0.05)  # Задержка для избежания rate limits
                except Exception as e:
                    logger.warning(f"Ошибка отправки пользователю {user_id}: {e}")
            await safe_edit_or_answer(
                message,
                f"✅ Рассылка завершена: отправлено {success_count} из {len(users)} пользователям.",
                parse_mode="HTML"
            )
            await return_to_main_menu(message, state)
        except Exception as e:
            logger.error(f"Ошибка при отправке рассылки: {e}", exc_info=True)
            await safe_edit_or_answer(
                message,
                "❌ Ошибка при отправке рассылки. Проверьте логи.",
                parse_mode="HTML"
            )
            await return_to_main_menu(message, state)
    else:
        await message.answer("❌ Подпись доступна только для медиа. Попробуйте снова.")
        await return_to_main_menu(message, state)

@router.callback_query(F.data == "cancel_broadcast")
async def cancel_broadcast(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Отменяет процесс рассылки в любом состоянии."""
    logger.info(f"Отмена рассылки пользователем {callback.from_user.id}")
    await state.clear()
    await state.set_state(AdminStates.main_menu)  # Явно устанавливаем состояние админ-панели
    await safe_edit_or_answer(
        callback.message,
        "Рассылка отменена",
        parse_mode="HTML"
    )
    await return_to_main_menu(callback.message, state)
    await callback.answer()