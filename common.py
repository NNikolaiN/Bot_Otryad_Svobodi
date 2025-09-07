from aiogram import types
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from typing import Optional
import logging
from config import ADMINS  # Импортируем ADMINS из config

logger = logging.getLogger(__name__)

async def is_admin(user_id: int) -> bool:
    """
    Асинхронно проверяет, является ли пользователь администратором.

    Args:
        user_id (int): ID пользователя.

    Returns:
        bool: True, если пользователь администратор, иначе False.
    """
    return user_id in ADMINS

async def get_main_menu_inline(user_id: int) -> InlineKeyboardMarkup:
    """
    Создаёт инлайн-клавиатуру для главного меню админ-панели с расположением кнопок:
    1 кнопка в первой строке, 2 кнопки во второй строке, 1 кнопка в третьей строке.

    Args:
        user_id (int): ID пользователя (используется для будущих расширений).

    Returns:
        InlineKeyboardMarkup: Клавиатура главного меню.
    """
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика и рефералы", callback_data="statistics")],
        [
            InlineKeyboardButton(text="⌨️ Кнопки", callback_data="edit_buttons"),
            InlineKeyboardButton(text="📬 Рассылка", callback_data="broadcast")
        ],
        [InlineKeyboardButton(text="🔍 Проверка чеков", callback_data="check_receipts")]
    ])

async def safe_edit_or_answer(message: types.Message, text: str, parse_mode: str = None, reply_markup: InlineKeyboardMarkup = None) -> None:
    """
    Безопасно редактирует или отправляет новое сообщение.

    Args:
        message (types.Message): Сообщение для редактирования или ответа.
        text (str): Текст сообщения.
        parse_mode (str, optional): Режим парсинга текста.
        reply_markup (InlineKeyboardMarkup, optional): Клавиатура.
    """
    try:
        await message.edit_text(text, parse_mode=parse_mode, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Ошибка при редактировании/отправке сообщения: {e}")
        await message.answer(text, parse_mode=parse_mode, reply_markup=reply_markup)

async def return_to_main_menu(message: types.Message, state: FSMContext) -> None:
    """
    Возвращает в главное меню и очищает состояние.

    Args:
        message (types.Message): Сообщение для отправки.
        state (FSMContext): Контекст состояния.
    """
    from .states import AdminStates  # Импорт внутри функции для избежания циклического импорта
    user_id = message.from_user.id
    await state.clear()
    await state.set_state(AdminStates.main_menu)
    await message.answer(
        "<b>Выбери раздел</b>",
        parse_mode="HTML",
        reply_markup=await get_main_menu_inline(user_id)
    )

async def return_to_previous_state(message: types.Message, state: FSMContext, previous_state: 'State') -> None:  # type: ignore
    """
    Возвращает в предыдущее состояние.

    Args:
        message (types.Message): Сообщение для отправки.
        state (FSMContext): Контекст состояния.
        previous_state (State): Предыдущее состояние.
    """
    await state.set_state(previous_state)
    await message.answer("Действие отменено.", parse_mode="HTML")