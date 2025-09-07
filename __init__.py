from aiogram import Router
from .admin_panel import router as main_router

router = Router()
router.include_router(main_router)