from aiogram import Router, types, F, Bot
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, MessageEntity
from config import TOKEN, ADMINS
from handlers.admin.states import AdminStates
from handlers.admin.admin_panel import admin_panel
from utils.storage import Storage
import json
import os
import time
import math
import logging
from typing import Optional

# Попытка импорта ChatTypeFilter с fallback
try:
    from aiogram.filters import ChatTypeFilter
except ImportError:
    from aiogram.filters import Filter

    class ChatTypeFilter(Filter):
        """Кастомный фильтр для ограничения бота определёнными типами чатов."""
        def __init__(self, chat_type: str | list[str]):
            self.chat_type = chat_type

        async def __call__(self, message: types.Message) -> bool:
            if isinstance(self.chat_type, str):
                return message.chat.type == self.chat_type
            return message.chat.type in self.chat_type

router = Router()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    handlers=[
        logging.FileHandler("bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class UserStates(StatesGroup):
    waiting_for_receipt = State()
    waiting_for_receipt_month = State()
    waiting_for_receipt_forever = State()

MAX_RECEIPTS = 3
RECEIPT_WINDOW = 7200
BOT_USERNAME = "nnSvobodaHelper_Bot"  # Замените на username вашего бота
REFERRAL_PAYOUT_PER_SUB = 5000  # Выплата за реферала с подпиской (в рублях)

def sanitize_html(text: str) -> str:
    """Возвращает текст без обработки HTML."""
    return text if text else ""

BUTTONS_FILE = "button.json"

async def load_buttons_menu() -> list:
    """Загружает меню кнопок из JSON-файла."""
    try:
        if os.path.exists(BUTTONS_FILE):
            with open(BUTTONS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f).get("menu", [])
        return []
    except Exception as e:
        logger.error(f"Ошибка загрузки меню кнопок: {e}")
        return []

async def get_main_menu(user_id: int, storage: Storage) -> ReplyKeyboardMarkup:
    """Создаёт главное меню для пользователя."""
    buttons = await storage.get_buttons()
    menu_layout = await load_buttons_menu()
    keyboard = []
    
    # Флаг для отслеживания добавления "ВХОД В ОТРЯД СВОБОДЫ🗽"
    join_button_added = False

    if not menu_layout:
        # Добавляем "ВХОД В ОТРЯД СВОБОДЫ🗽" только один раз, если активна
        if "ВХОД В ОТРЯД СВОБОДЫ🗽" in buttons and buttons["ВХОД В ОТРЯД СВОБОДЫ🗽"].get("active", True) and not join_button_added:
            keyboard.append([KeyboardButton(text="ВХОД В ОТРЯД СВОБОДЫ🗽")])
            join_button_added = True
        
        # Фильтруем кнопки, исключая административные, служебные и receipt_approve_message
        allowed_buttons = [
            btn_name for btn_name, btn_info in buttons.items()
            if btn_info.get("active", True) and btn_name not in [
                "Статистика и рефералы", "Панель Управления⚙️", "Сообщение Пропуск в Отряд ✅"
            ]
            and (btn_name != "ВХОД В ОТРЯД СВОБОДЫ🗽" or not join_button_added)
        ]
        
        for i in range(0, len(allowed_buttons), 2):
            row = [KeyboardButton(text=allowed_buttons[i])]
            if i + 1 < len(allowed_buttons):
                row.append(KeyboardButton(text=allowed_buttons[i + 1]))
            keyboard.append(row)
    else:
        for row in menu_layout:
            row_buttons = []
            for btn_name in row:
                if btn_name in buttons and buttons[btn_name].get("active", True) and btn_name not in [
                    "Статистика и рефералы", "Панель Управления⚙️", "Редактировать сообщения",
                    "receipt_messages", "receipt_actions", "receipt_approve_message"
                ]:
                    if btn_name == "ВХОД В ОТРЯД СВОБОДЫ🗽" and not join_button_added:
                        row_buttons.append(KeyboardButton(text=btn_name))
                        join_button_added = True
                    elif btn_name != "ВХОД В ОТРЯД СВОБОДЫ🗽":
                        row_buttons.append(KeyboardButton(text=btn_name))
            if row_buttons:
                keyboard.append(row_buttons)
    
    # Добавляем админские кнопки только для админов
    if user_id in ADMINS:
        keyboard.append([KeyboardButton(text="Панель Управления⚙️")])
    
    # Добавляем кнопку "Рефералка 📊" только для пользователей с активной реферальной программой
    users = await storage.get_users()
    user = users.get(str(user_id), {})
    if user.get("is_referral_active", False):
        keyboard.append([KeyboardButton(text="Рефералка 📊")])

    logger.debug(f"Сформировано главное меню для пользователя {user_id} с кнопками: {[btn.text for row in keyboard for btn in row]}")
    return ReplyKeyboardMarkup(keyboard=keyboard)

@router.message(Command("start"), ChatTypeFilter(chat_type="private"))
async def cmd_start(message: types.Message, state: FSMContext, storage: Storage, bot: Bot) -> None:
    """Обрабатывает команду /start."""
    await state.clear()
    user_id = message.from_user.id
    username = message.from_user.username
    logger.debug(f"Обработка /start для пользователя {user_id} с именем {username}")

    # Проверяем, есть ли реферальный код в команде /start
    args = message.text.split(maxsplit=1)
    parent_id = None
    if len(args) > 1:
        ref_code = args[1]
        referrer = await storage.get_user_by_referral_code(ref_code)
        if referrer and referrer["user_id"] != user_id:
            parent_id = str(referrer["user_id"])
            try:
                await storage.add_referral(user_id, referrer["user_id"])
            except Exception as e:
                logger.warning(f"Не удалось добавить реферала для {user_id}: {e}")

    # Регистрируем пользователя
    await storage.add_user(user_id, username, parent_id=parent_id)

    await message.answer(
        f"<b>Приветствую, @{username or user_id}!</b>\n",
        parse_mode="HTML",
        reply_markup=await get_main_menu(user_id, storage)
    )

@router.message(Command("referral"), ChatTypeFilter(chat_type="private"))
async def cmd_referral(message: types.Message, storage: Storage) -> None:
    """Обрабатывает команду /referral."""
    user_id = message.from_user.id
    users = await storage.get_users()
    user = users.get(str(user_id))
    if not user:
        await message.answer("❌ Вы не зарегистрированы. Напишите /start.")
        return

    # Генерируем реферальный код, если его нет
    if not user.get("referral_code"):
        referral_code = str(user_id)
        await storage.set_referral_code(user_id, referral_code)
    else:
        referral_code = user["referral_code"]

    # Активируем реферальную программу
    await storage.activate_referral_program(user_id)

    ref_link = f"https://t.me/{BOT_USERNAME}?start={referral_code}"
    await message.answer(
        f"🔗 <b>Ваша реферальная ссылка:</b>\n{ref_link}\n"
        "Нажмите 'Рефералка 📊' в меню, чтобы посмотреть статистику.",
        parse_mode="HTML",
        reply_markup=await get_main_menu(user_id, storage)
    )

@router.message(F.text == "Рефералка 📊", ChatTypeFilter(chat_type="private"))
async def referral_panel(message: types.Message, storage: Storage) -> None:
    """Отображает реферальную статистику."""
    user_id = message.from_user.id
    users = await storage.get_users()
    user = users.get(str(user_id))
    if not user or not user.get("is_referral_active", False):
        await message.answer("❌ Вы не участвуете в реферальной программе. Напишите /referral.")
        return

    referrals_count = await storage.get_referrals_count(user_id)
    subscribed_referrals = await storage.get_subscribed_referrals_count(user_id)
    buttons = await storage.get_buttons()
    payout_per_sub = buttons.get("Рефералка 📊", {}).get("payout_per_sub", REFERRAL_PAYOUT_PER_SUB)
    payout = subscribed_referrals * payout_per_sub

    referral_code = user.get("referral_code", "Не указан")
    ref_link = f"https://t.me/{BOT_USERNAME}?start={referral_code}"

    await message.answer(
        f"📈<b>ВАША СТАТИСТИКА</b>\n\n"
        f"Подписки: <b>{subscribed_referrals}</b>\n"
        f"Переходы: {referrals_count}\n\n"
        f"💰Сумма к выплате: <b>{payout}</b> <i>рублей</i>\n\n"
        f"Ваша ссылка:\n{ref_link}",
        parse_mode="HTML",
        reply_markup=await get_main_menu(user_id, storage)
    )

@router.message(F.text == "Панель Управления⚙️", ChatTypeFilter(chat_type="private"))
async def enter_admin_panel(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """Открывает админ-панель."""
    user_id = message.from_user.id
    if user_id not in ADMINS:
        logger.warning(f"Попытка доступа к админ-панели не-админом: {user_id}")
        await message.answer("Нет доступа.", parse_mode="HTML")
        return
    
    await admin_panel(message, state)

@router.message(F.text, ~F.text.in_(["❌ Отменить", "Панель Управления⚙️", "Рефералка 📊"]), ChatTypeFilter(chat_type="private"))
async def handle_button(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """Обрабатывает нажатие на кнопку меню."""
    btn_name = message.text
    buttons = await storage.get_buttons()
    if btn_name not in buttons or not buttons[btn_name].get("active", True):
        await message.answer("❌ Эта кнопка недоступна.", parse_mode="HTML", reply_markup=await get_main_menu(message.from_user.id, storage))
        return
    
    messages = buttons[btn_name].get("messages", [])
    if not messages:
        await message.answer("❌ Нет сообщений для этой кнопки.", parse_mode="HTML", reply_markup=await get_main_menu(message.from_user.id, storage))
        return
    
    inline_buttons = await storage.get_inline_buttons(btn_name) if btn_name == "ВХОД В ОТРЯД СВОБОДЫ🗽" else []
    inline_keyboard = None
    if inline_buttons:
        inline_keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=btn["text"], callback_data=btn["callback_data"])
                for btn in inline_buttons if btn["active"]
            ]
        ])
    
    for msg in messages:
        try:
            msg_type = msg.get("type")
            caption = msg.get("caption")
            content = msg.get("content")
            entities = [MessageEntity(**e) for e in msg.get("entities", [])] if msg.get("entities") else None
            caption_entities = [MessageEntity(**e) for e in msg.get("caption_entities", [])] if msg.get("caption_entities") else None
            reply_markup = inline_keyboard if (btn_name == "ВХОД В ОТРЯД СВОБОДЫ🗽" and msg == messages[-1]) else None
            
            if msg_type == "text":
                await message.answer(content, entities=entities, disable_web_page_preview=True, reply_markup=reply_markup)
            elif msg_type == "voice":
                await message.bot.send_voice(message.chat.id, msg["file_id"], caption=caption, caption_entities=caption_entities, reply_markup=reply_markup)
            elif msg_type == "video_note":
                await message.bot.send_video_note(message.chat.id, msg["file_id"], reply_markup=reply_markup)
                if caption:
                    await message.answer(caption, entities=caption_entities)
            elif msg_type == "photo":
                await message.bot.send_photo(message.chat.id, msg["file_id"], caption=caption, caption_entities=caption_entities, reply_markup=reply_markup)
            elif msg_type == "video":
                await message.bot.send_video(message.chat.id, msg["file_id"], caption=caption, caption_entities=caption_entities, reply_markup=reply_markup)
        except Exception as e:
            logger.error(f"Ошибка отправки сообщения для кнопки {btn_name}: {e}")
            await message.answer("❌ Ошибка при отправке сообщения.", parse_mode="HTML")
            continue

@router.callback_query(F.data == "join_month")
async def handle_join_month(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """Обрабатывает выбор месячной подписки."""
    await callback.message.delete_reply_markup()
    message_data = await storage.get_inline_message("ВХОД В ОТРЯД СВОБОДЫ🗽", "join_month")
    content = message_data.get("content", "Сообщение не настроено.")
    entities = [MessageEntity(**e) for e in message_data.get("entities", [])] if message_data.get("entities") else None
    
    await callback.message.answer(
        content,
        entities=entities,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Я оплатил • Отправить чек", callback_data="paid_month")]
        ])
    )
    await callback.answer()

@router.callback_query(F.data == "join_forever")
async def handle_join_forever(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """Обрабатывает выбор пожизненной подписки."""
    await callback.message.delete_reply_markup()
    message_data = await storage.get_inline_message("ВХОД В ОТРЯД СВОБОДЫ🗽", "join_forever")
    content = message_data.get("content", "Сообщение не настроено.")
    entities = [MessageEntity(**e) for e in message_data.get("entities", [])] if message_data.get("entities") else None
    
    await callback.message.answer(
        content,
        entities=entities,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Я оплатил • Отправить чек", callback_data="paid_forever")]
        ])
    )
    await callback.answer()

@router.callback_query(F.data == "paid_month")
async def handle_paid_month(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """Запрашивает чек для месячной подписки."""
    await callback.message.delete_reply_markup()
    await callback.message.answer(
        "Отправьте фото или документ чека.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="❌ Отменить")]],
            resize_keyboard=True
        )
    )
    await state.set_state(UserStates.waiting_for_receipt_month)
    await callback.answer()

@router.callback_query(F.data == "paid_forever")
async def handle_paid_forever(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """Запрашивает чек для пожизненной подписки."""
    await callback.message.delete_reply_markup()
    await callback.message.answer(
        "Отправьте фото или документ чека.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="❌ Отменить")]],
            resize_keyboard=True
        )
    )
    await state.set_state(UserStates.waiting_for_receipt_forever)
    await callback.answer()

@router.message(StateFilter(UserStates.waiting_for_receipt_month, UserStates.waiting_for_receipt_forever), F.photo | F.document, ChatTypeFilter(chat_type="private"))
async def handle_receipt(message: types.Message, state: FSMContext, bot: Bot, storage: Storage) -> None:
    """Обрабатывает отправку чека."""
    user_id = message.from_user.id
    current_time = time.time()
    
    await storage.clean_receipt_history(user_id)
    
    receipt_history = await storage.get_receipt_history(user_id)
    recent_receipts = [ts for ts in receipt_history if current_time - ts < RECEIPT_WINDOW]
    
    if len(recent_receipts) >= MAX_RECEIPTS:
        oldest_receipt_time = min(recent_receipts)
        time_left = RECEIPT_WINDOW - (current_time - oldest_receipt_time)
        minutes_left = math.ceil(time_left / 60)
        await message.answer(
            f"❌ Вы достигли лимита ({MAX_RECEIPTS} чека за 2 часа). "
            f"Попробуйте снова через {minutes_left} минут.",
            parse_mode="HTML",
            reply_markup=await get_main_menu(user_id, storage)
        )
        await state.clear()
        return
    
    file_id = message.photo[-1].file_id if message.photo else message.document.file_id
    file_type = "photo" if message.photo else "document"
    subscription_type = "Месяц" if await state.get_state() == UserStates.waiting_for_receipt_month.state else "Навсегда"
    
    await storage.add_receipt(user_id, file_id, file_type, subscription_type)
    await storage.add_receipt_history(user_id, current_time)
    
    # Подготавливаем инлайн-клавиатуру для действий админа
    inline_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"approve_receipt_file_{file_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_receipt_file_{file_id}")
        ]
    ])
    
    for admin_id in ADMINS:
        try:
            await bot.send_message(
                admin_id,
                f"Новый чек от пользователя {message.from_user.username} на {subscription_type}"
            )
            if file_type == "photo":
                await bot.send_photo(admin_id, file_id, reply_markup=inline_keyboard)
            elif file_type == "document":
                await bot.send_document(admin_id, file_id, reply_markup=inline_keyboard)
        except Exception as e:
            logger.error(f"Ошибка отправки чека админу {admin_id}: {e}")
    
    await message.answer(
        f"Ваш чек для подписки '{subscription_type}' отправлен на проверку. Ожидайте подтверждения.",
        parse_mode="HTML",
        reply_markup=await get_main_menu(user_id, storage)
    )
    await state.clear()

@router.message(F.text == "❌ Отменить", StateFilter(*UserStates), ChatTypeFilter(chat_type="private"))
async def cancel_action(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """Отменяет действие пользователя."""
    await state.clear()
    await message.answer(
        "Действие отменено.",
        parse_mode="HTML",
        reply_markup=await get_main_menu(message.from_user.id, storage)
    )

@router.message(ChatTypeFilter(chat_type="private"))
async def handle_unknown(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """Обрабатывает неизвестные команды."""
    current_state = await state.get_state()
    if current_state in [s.state for s in AdminStates]:
        return
    logger.debug(f"handle_unknown triggered: {message.text}")
    await message.answer(
        "❌ Неизвестная команда. Выберите действие из меню.",
        parse_mode="HTML",
        reply_markup=await get_main_menu(message.from_user.id, storage)
    )

@router.message(ChatTypeFilter(chat_type=["group", "supergroup"]))
async def ignore_group_messages(message: types.Message) -> None:
    """Игнорирует сообщения в группах и супергруппах."""
    logger.debug(f"Получено сообщение в группе {message.chat.id}, игнорируем.")
    return