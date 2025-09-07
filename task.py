import asyncio
import logging
from aiogram import Bot
import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from utils.storage import Storage
from datetime import datetime
import time
from config import TOKEN  

# Настройка логгера
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
handler = logging.FileHandler("bot.log", encoding="utf-8")
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)

GROUP_CHAT_ID = -1002174340388  # ID группы (замените на актуальный ID)

async def check_subscriptions(bot: Bot, storage: Storage) -> None:
    """
    Периодическая задача для проверки подписок пользователей.
    Отправляет уведомления за 5, 3 и в день окончания подписки.
    Исключает пользователей с истёкшей подпиской из группы.
    """
    logger.info("Задача check_subscriptions запущена")

    # Проверка статуса бота в группе
    try:
        bot_member = await bot.get_chat_member(GROUP_CHAT_ID, (await bot.get_me()).id)
        if bot_member.status not in ["administrator", "creator"]:
            logger.error(f"Бот не является администратором в чате {GROUP_CHAT_ID}. Статус: {bot_member.status}")
        else:
            logger.info(f"Бот является администратором в чате {GROUP_CHAT_ID}")
    except TelegramBadRequest as e:
        logger.error(f"Ошибка проверки статуса бота в чате {GROUP_CHAT_ID}: {str(e)}")
        return

    while True:
        try:
            logger.debug("Начало цикла проверки подписок")
            current_time = time.time()
            logger.debug(f"Текущее время (Unix): {current_time}, (человекочитаемый): {datetime.fromtimestamp(current_time)}")

            # Логируем всех пользователей с expires_at для отладки
            async with storage.db.get_connection() as db:
                cursor = await db.execute("SELECT user_id, username, expires_at FROM users WHERE expires_at IS NOT NULL")
                users = await cursor.fetchall()
                logger.debug(f"Пользователи с не-NULL expires_at: {len(users)}")
                for user in users:
                    expiry_date = datetime.fromtimestamp(user[2]).strftime("%Y-%m-%d %H:%M:%S") if user[2] else "NULL"
                    username = user[1] if user[1] else f"ID {user[0]}"
                    logger.debug(f"Пользователь {user[0]} (@{username}), expires_at: {expiry_date}")

            # Проверяем истёкшие подписки
            logger.debug("Проверка истёкших подписок")
            expired_users = await storage.get_expired_subscriptions()
            logger.debug(f"Найдено пользователей с истёкшей подпиской: {len(expired_users)}")
            for user in expired_users:
                user_id = user["user_id"]
                username = user["username"] or f"ID {user_id}"
                expires_at = user["expires_at"]
                expiry_date = datetime.fromtimestamp(expires_at).strftime("%Y-%m-%d %H:%M:%S")
                logger.debug(f"Обработка истёкшей подписки для пользователя {user_id} (@{username}), expires_at: {expiry_date}")

                try:
                    # Проверяем, является ли пользователь участником чата/группы
                    member = await bot.get_chat_member(GROUP_CHAT_ID, user_id)
                    logger.debug(f"Статус пользователя {user_id} в чате: {member.status}")
                    if member.status in ["member", "administrator", "creator"]:
                        await bot.ban_chat_member(GROUP_CHAT_ID, user_id)
                        await bot.unban_chat_member(GROUP_CHAT_ID, user_id)  # Разбаниваем для возможности возврата
                        await bot.send_message(
                            user_id,
                            "<b>Твоя подписка истекла</b>",
                            parse_mode="HTML",
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="Купить подписку навсегда 🗽", callback_data="extend_forever")]
                            ])
                        )
                        logger.info(f"Пользователь {user_id} (@{username}) исключён из чата из-за истёкшей подписки")
                    # Сбрасываем expires_at
                    await storage.set_subscription_expiry(user_id, None)
                    logger.debug(f"expires_at для пользователя {user_id} сброшено на NULL")
                except TelegramForbiddenError as e:
                    logger.warning(f"Не удалось исключить пользователя {user_id} (@{username}) или отправить сообщение (возможно, бот заблокирован): {str(e)}")
                except TelegramBadRequest as e:
                    logger.warning(f"Ошибка при работе с пользователем {user_id} (@{username}) в чате: {str(e)}")
                except Exception as e:
                    logger.error(f"Неизвестная ошибка при исключении пользователя {user_id} (@{username}): {str(e)}", exc_info=True)

            # Проверяем подписки, истекающие через 5, 3 и 0 дней
            for days_left in [5, 3, 0]:
                logger.debug(f"Начало проверки подписок, истекающих через {days_left} дней")
                users = await storage.get_users_with_expiring_subscriptions(days_left)
                logger.debug(f"Найдено пользователей с истекающей подпиской через {days_left} дней: {len(users)}")
                for user in users:
                    user_id = user["user_id"]
                    username = user["username"] or f"ID {user_id}"
                    expires_at = user["expires_at"]
                    expiry_date = datetime.fromtimestamp(expires_at).strftime("%Y-%m-%d %H:%M:%S")
                    logger.debug(f"Обработка пользователя {user_id} (@{username}), expires_at: {expiry_date}")

                    message = (
                        f"<b>Твоя подписка истекает через {days_left} дней!</b>\n"
                        f"Дата окончания: {expiry_date}\n\n"
                        f"Ты можешь докупить подписку навсегда"
                        f"Нажмите кнопку ниже, чтобы это сделать"
                    ) if days_left > 0 else (
                        f"<b>Твоя подписка истекает сегодня!</b>\n"
                        f"Ты можешь докупить подписку навсегда"
                        f"Нажмите кнопку ниже, чтобы оформить."
                    )

                    try:
                        await bot.send_message(
                            user_id,
                            message,
                            parse_mode="HTML",
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="Купить подписку навсегда 🗽", callback_data="extend_forever")]
                            ])
                        )
                        logger.info(f"Уведомление отправлено пользователю {user_id} (@{username}) (истекает через {days_left} дней)")
                    except TelegramForbiddenError as e:
                        logger.warning(f"Не удалось отправить уведомление пользователю {user_id} (@{username}) (возможно, бот заблокирован): {str(e)}")
                    except TelegramBadRequest as e:
                        logger.warning(f"Ошибка отправки уведомления пользователю {user_id} (@{username}): {str(e)}")
                    except Exception as e:
                        logger.error(f"Неизвестная ошибка при отправке уведомления пользователю {user_id} (@{username}): {str(e)}", exc_info=True)

            logger.debug("Цикл проверки подписок завершён")

        except Exception as e:
            logger.error(f"Критическая ошибка в задаче проверки подписок: {str(e)}", exc_info=True)
            logger.debug("Попытка продолжения работы задачи после ошибки")

        logger.debug("Ожидание следующего цикла проверки (60 секунд)")
        await asyncio.sleep(86400)

async def handle_extend_forever(callback: CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает нажатие на кнопку "Купить подписку навсегда 🗽".
    """
    await callback.message.delete_reply_markup()
    message_data = await storage.get_inline_message("ВХОД В ОТРЯД СВОБОДЫ🗽", "join_forever")
    content = message_data.get("content", "Сообщение не настроено.")
    entities = [types.MessageEntity(**e) for e in message_data.get("entities", [])] if message_data.get("entities") else None
    
    await callback.message.answer(
        content,
        entities=entities,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Я оплатил • Отправить чек", callback_data="paid_forever")]
        ])
    )
    await callback.answer()

# Временная функция для ручного запуска задачи (для тестов)
async def run_manual_check():
    """Функция для ручного запуска задачи check_subscriptions для отладки."""
    logger.info("Ручной запуск задачи check_subscriptions")
    bot = Bot(token=TOKEN)  # Используем токен из config.py
    storage = Storage()
    await storage.init()
    try:
        await check_subscriptions(bot, storage)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(run_manual_check())  # Ручной запуск для теста