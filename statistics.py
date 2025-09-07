from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import StateFilter
from .common import safe_edit_or_answer, return_to_main_menu, is_admin
from .states import AdminStates
from utils.storage import Storage
import logging

router = Router()
logger = logging.getLogger(__name__)

@router.callback_query(F.data == "statistics", StateFilter(AdminStates.main_menu))
async def handle_statistics(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает запрос на отображение общей статистики.
    """
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка доступа к статистике не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return

    try:
        users = await storage.get_users()
        total_users = len(users)
        receipts = await storage.get_receipts()
        sales = sum(1 for r in receipts if r["status"] == "approved")
        referrals_count = await storage.get_referrals_count(callback.from_user.id)
        subscribed_count = await storage.get_subscribed_referrals_count(callback.from_user.id)

        text = "<b><u>Статистика юзеров</u></b>\n\n"
        text += f"<b>Всего пользователей: <i>{total_users}</i></b>\n"
        text += f"<b>Активные оплаты: <i>{sales}</i></b>\n"

        reply_markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Обновить", callback_data="refresh_all_stats")],
            [InlineKeyboardButton(text="👥 Реф.система", callback_data="referral_stats")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
        ])

        await safe_edit_or_answer(
            callback.message,
            text,
            parse_mode="HTML",
            reply_markup=reply_markup
        )
        await state.set_state(AdminStates.statistics_main)
        await callback.answer()

    except Exception as e:
        logger.error(f"Ошибка при получении общей статистики: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при загрузке статистики. Попробуйте позже.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Обновить", callback_data="refresh_all_stats")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
            ])
        )
        await callback.answer()

async def handle_referral_stats(
    event: types.CallbackQuery | types.Message,
    state: FSMContext,
    storage: Storage
) -> None:
    """
    Обрабатывает запрос на отображение реферальной статистики.

    Args:
        event: Событие (CallbackQuery или Message).
        state: Контекст состояния FSM.
        storage: Хранилище данных.
    """
    user_id = event.from_user.id
    message = event.message if isinstance(event, types.CallbackQuery) else event

    if not await is_admin(user_id):
        logger.warning(f"Попытка доступа к реферальной статистике не-админом: {user_id}")
        await safe_edit_or_answer(message, "❌ Нет доступа.", parse_mode="HTML")
        if isinstance(event, types.CallbackQuery):
            await event.answer()
        return

    try:
        referrals_count = await storage.get_referrals_count(user_id)
        subscribed_count = await storage.get_subscribed_referrals_count(user_id)
        buttons = await storage.get_buttons()
        payout_per_sub = buttons.get("Статистика и рефералы", {}).get("payout_per_sub", 100)

        text = "<b>ОБЩАЯ СТАТИСТИКА</b>\n\n"
        text += f"<b>Переходы:</b> {referrals_count}\n"
        text += f"<b>Подписки:</b> {subscribed_count}\n\n"
        text += f"<b>Выплата за подписчика:</b> {payout_per_sub} руб."

        reply_markup = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🏆 Топ подписок", callback_data="top_referrals"),
                InlineKeyboardButton(text="🔄 Сбросить рефералы", callback_data="reset_payout")
            ],
            [
                InlineKeyboardButton(text="💰 Изменить выплату за подписчика", callback_data="set_payout")
            ],
            [
                InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_statistics")
            ]
        ])

        await safe_edit_or_answer(
            message,
            text,
            parse_mode="HTML",
            reply_markup=reply_markup
        )
        await state.set_state(AdminStates.referral_stats)
        if isinstance(event, types.CallbackQuery):
            await event.answer()

    except Exception as e:
        logger.error(f"Ошибка при получении реферальной статистики: {e}", exc_info=True)
        await safe_edit_or_answer(
            message,
            "❌ Ошибка при загрузке реферальной статистики. Попробуйте позже.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
            ])
        )
        if isinstance(event, types.CallbackQuery):
            await event.answer()

@router.callback_query(F.data == "referral_stats", StateFilter(AdminStates.statistics_main, AdminStates.top_referrals))
async def handle_referral_stats_callback(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обработчик для callback-запроса реферальной статистики.
    """
    await handle_referral_stats(callback, state, storage)

@router.callback_query(F.data == "refresh_all_stats", StateFilter(AdminStates.statistics_main, AdminStates.referral_stats, AdminStates.top_referrals))
async def handle_refresh_all_stats(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает запрос на обновление всех статистических данных.
    """
    current_state = await state.get_state()
    await state.set_state(AdminStates.refresh_all_stats)

    try:
        # Fetch all data
        users = await storage.get_users()
        receipts = await storage.get_receipts()
        referrals_count = await storage.get_referrals_count(callback.from_user.id)
        subscribed_count = await storage.get_subscribed_referrals_count(callback.from_user.id)
        top_referrers = await storage.get_top_referrers(limit=50)
        buttons = await storage.get_buttons()

        # Store data in FSM context to avoid re-fetching
        await state.update_data(
            users=users,
            receipts=receipts,
            referrals_count=referrals_count,
            subscribed_count=subscribed_count,
            top_referrers=top_referrers,
            buttons=buttons
        )

        # Redirect to the appropriate view based on the previous state
        if current_state == AdminStates.statistics_main.state:
            await handle_statistics(callback, state, storage)
        elif current_state == AdminStates.referral_stats.state:
            await handle_referral_stats(callback, state, storage)
        elif current_state == AdminStates.top_referrals.state:
            data = await state.get_data()
            current_page = data.get("current_page", 1)
            await show_referral_page(callback.message, state, storage, top_referrers, current_page)

    except Exception as e:
        logger.error(f"Ошибка при обновлении всех статистических данных: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при обновлении данных. Попробуйте позже.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Обновить все данные", callback_data="refresh_all_stats")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
            ])
        )
        await callback.answer()

@router.callback_query(F.data == "top_referrals", StateFilter(AdminStates.referral_stats))
async def handle_top_referrals(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает запрос на отображение топа рефереров.
    """
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка доступа к топ рефереров не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return

    try:
        top_referrers = await storage.get_top_referrers(limit=50)
        if not top_referrers:
            await safe_edit_or_answer(
                callback.message,
                "🏆 <b>Топ рефереров</b>\n\nНет данных о рефералах.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="referral_stats")]
                ])
            )
            await state.set_state(AdminStates.top_referrals)
            await callback.answer()
            return

        await show_referral_page(callback.message, state, storage, top_referrers, page=1)

    except Exception as e:
        logger.error(f"Ошибка при получении топ рефереров: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при загрузке топ рефереров. Попробуйте позже.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="referral_stats")]
            ])
        )
        await callback.answer()

async def show_referral_page(message: types.Message, state: FSMContext, storage: Storage, top_referrers: list, page: int) -> None:
    """
    Отображает страницу топа рефереров с пагинацией.
    """
    PER_PAGE = 5
    total_pages = (len(top_referrers) + PER_PAGE - 1) // PER_PAGE
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * PER_PAGE
    end_idx = start_idx + PER_PAGE
    current_referrers = top_referrers[start_idx:end_idx]

    text = "🏆 <b>Топ рефереров</b>\n\n"
    inline_keyboard = [ ]
    for i, referrer in enumerate(current_referrers, start_idx + 1):
        username = referrer['username'] or f"ID {referrer['referrer_id']}"
        referral_count = referrer['referral_count']
        callback_data = f"referral_{referrer['referrer_id']}"
        inline_keyboard.append([InlineKeyboardButton(text=f"@{username} {referral_count}", callback_data=callback_data)])

    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton(text="⬅ Назад", callback_data=f"prev_page_{page}"))
    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton(text="➡️ Вперед", callback_data=f"next_page_{page}"))
    if nav_buttons:
        inline_keyboard.append(nav_buttons)

    inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="referral_stats")])

    await state.update_data(top_referrers=top_referrers, current_page=page)
    await safe_edit_or_answer(
        message,
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_keyboard)
    )
    await state.set_state(AdminStates.top_referrals)

@router.callback_query(F.data.startswith("prev_page_"))
async def handle_prev_page(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает переход на предыдущую страницу топа рефереров.
    """
    data = await state.get_data()
    top_referrers = data.get("top_referrers", [])
    current_page = data.get("current_page", 1)
    new_page = current_page - 1
    await show_referral_page(callback.message, state, storage, top_referrers, new_page)
    await callback.answer()

@router.callback_query(F.data.startswith("next_page_"))
async def handle_next_page(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает переход на следующую страницу топа рефереров.
    """
    data = await state.get_data()
    top_referrers = data.get("top_referrers", [])
    current_page = data.get("current_page", 1)
    new_page = current_page + 1
    await show_referral_page(callback.message, state, storage, top_referrers, new_page)
    await callback.answer()

@router.callback_query(F.data.startswith("referral_"))
async def handle_referral_details(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает запрос на отображение деталей реферала.
    """
    referrer_id = int(callback.data.replace("referral_", ""))
    referrer = next((r for r in (await state.get_data()).get("top_referrers", []) if r["referrer_id"] == referrer_id), None)
    if referrer:
        username = referrer['username'] or f"ID {referrer['referrer_id']}"
        referral_count = referrer['referral_count']
        text = f"ℹ️ <b>Детали реферала</b>\n\n@{username}\nРефералов: {referral_count}"
        await safe_edit_or_answer(
            callback.message,
            text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_top")]
            ])
        )
    await state.set_state(AdminStates.top_referrals)
    await callback.answer()

@router.callback_query(F.data == "back_to_top", StateFilter(AdminStates.top_referrals))
async def back_to_top_referrals(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Возвращает к списку топа рефереров.
    """
    data = await state.get_data()
    top_referrers = data.get("top_referrers", [])
    current_page = data.get("current_page", 1)
    await show_referral_page(callback.message, state, storage, top_referrers, current_page)
    await callback.answer()

@router.callback_query(F.data == "set_payout", StateFilter(AdminStates.referral_stats))
async def handle_set_payout(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Запрашивает ввод новой суммы выплаты за подписчика.
    """
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка изменения выплаты не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return

    await state.set_state(AdminStates.set_referral_payout)
    await safe_edit_or_answer(
        callback.message,
        "<b>Введите новую сумму выплаты за подписчика</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отмена", callback_data="cancel")]
        ])
    )
    await callback.answer()

@router.message(AdminStates.set_referral_payout, F.text)
async def process_set_payout(message: types.Message, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает ввод новой суммы выплаты за подписчика.
    """
    try:
        new_payout = int(message.text.strip())
        if new_payout < 0:
            await message.answer("❌ Сумма не может быть отрицательной. Попробуйте снова.")
            return

        buttons = await storage.get_buttons()
        if "Статистика и рефералы" in buttons:
            button_data = buttons["Статистика и рефералы"]
            if not isinstance(button_data, dict):
                button_data = {}
            button_data["payout_per_sub"] = new_payout
            await storage.update_button("Статистика и рефералы", button_data)
        else:
            await storage.update_button("Статистика и рефералы", {"payout_per_sub": new_payout})

        await safe_edit_or_answer(
            message,
            f"✅ Выплата за подписку изменена на {new_payout} руб.",
            parse_mode="HTML"
        )
        await handle_referral_stats(message, state, storage)
    except ValueError:
        await message.answer("❌ Введите корректное число. Попробуйте снова.")
    except Exception as e:
        logger.error(f"Ошибка при изменении выплаты: {e}", exc_info=True)
        await message.answer("❌ Ошибка при изменении выплаты. Попробуйте позже.")
    finally:
        await state.set_state(AdminStates.referral_stats)

@router.callback_query(F.data == "reset_payout", StateFilter(AdminStates.referral_stats))
async def handle_reset_payout_confirmation(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Запрашивает подтверждение сброса данных по рефералам.
    """
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка сброса рефералов не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return

    await state.set_state(AdminStates.confirm_reset_payout)
    await safe_edit_or_answer(
        callback.message,
        "<b>⚠️ Внимание!</b>\nВы собираетесь сбросить все данные по рефералам. Это действие необратимо. Подтвердите сброс?",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_reset")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]
        ])
    )
    await callback.answer()

@router.callback_query(F.data == "confirm_reset", StateFilter(AdminStates.confirm_reset_payout))
async def handle_reset_payout(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Выполняет сброс данных по рефералам.
    """
    if not await is_admin(callback.from_user.id):
        logger.warning(f"Попытка подтверждения сброса не-админом: {callback.from_user.id}")
        await safe_edit_or_answer(callback.message, "❌ Нет доступа.", parse_mode="HTML")
        await callback.answer()
        return

    try:
        async with storage.db.get_connection() as db:
            await db.execute("DELETE FROM referrals")
            await db.commit()
        logger.info("Все данные по рефералам успешно сброшены")
        await safe_edit_or_answer(
            callback.message,
            "✅ Все данные по рефералам успешно сброшены.",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Ошибка при сбросе данных рефералов: {e}", exc_info=True)
        await safe_edit_or_answer(
            callback.message,
            "❌ Ошибка при сбросе данных рефералов. Попробуйте позже.",
            parse_mode="HTML"
        )
    finally:
        await state.set_state(AdminStates.referral_stats)
        await handle_referral_stats(callback, state, storage)

@router.callback_query(F.data == "cancel", StateFilter(AdminStates.set_referral_payout, AdminStates.referral_stats, AdminStates.top_referrals, AdminStates.confirm_reset_payout, AdminStates.refresh_all_stats))
async def cancel_action(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Обрабатывает отмену действия.
    """
    current_state = await state.get_state()
    if current_state == AdminStates.set_referral_payout.state:
        await state.set_state(AdminStates.referral_stats)
        await safe_edit_or_answer(callback.message, "Действие отменено.", parse_mode="HTML")
    elif current_state in [AdminStates.referral_stats.state, AdminStates.top_referrals.state, AdminStates.refresh_all_stats.state]:
        await return_to_main_menu(callback.message, state)
    elif current_state == AdminStates.confirm_reset_payout.state:
        await state.set_state(AdminStates.referral_stats)
        await handle_referral_stats(callback, state, storage)
    await callback.answer()

@router.callback_query(F.data == "back_to_main", StateFilter(AdminStates.statistics_main, AdminStates.referral_stats, AdminStates.top_referrals, AdminStates.refresh_all_stats))
async def back_to_main_menu_handler(callback: types.CallbackQuery, state: FSMContext) -> None:
    """
    Возвращает в главное меню админ-панели.
    """
    from .common import get_main_menu_inline
    await safe_edit_or_answer(
        callback.message,
        "<b>Выбери раздел</b>",
        parse_mode="HTML",
        reply_markup=await get_main_menu_inline(callback.from_user.id)
    )
    await state.set_state(AdminStates.main_menu)
    await callback.answer()

@router.callback_query(F.data == "back_to_statistics", StateFilter(AdminStates.referral_stats, AdminStates.top_referrals))
async def back_to_statistics(callback: types.CallbackQuery, state: FSMContext, storage: Storage) -> None:
    """
    Возвращает к общей статистике.
    """
    await handle_statistics(callback, state, storage)
    await callback.answer()