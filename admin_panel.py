# admin_panel.py
from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram import types
from .broadcast import router as broadcast_router
from .buttons import router as buttons_router
from .receipts import router as receipts_router
from .statistics import router as statistics_router
from .common import is_admin, return_to_main_menu
import logging

router = Router()

# Объединяем все роутеры подмодулей
router.include_router(broadcast_router)
router.include_router(buttons_router)
router.include_router(receipts_router)
router.include_router(statistics_router)

logger = logging.getLogger(__name__)

async def admin_panel(message: types.Message, state: FSMContext) -> None:
    """Обработчик для входа в админ-панель."""
    logger.info(f"Команда /admin от {message.from_user.id}")
    if not await is_admin(message.from_user.id):  # Используем await, так как is_admin теперь async
        logger.warning(f"Попытка доступа к админ-панели не-админом: {message.from_user.id}")
        await message.answer("Нет доступа.")
        return
    await return_to_main_menu(message, state)

__all__ = ["router", "admin_panel"]