# main.py
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from config import TOKEN
from handlers import user, admin
from middlewares.storage import StorageMiddleware
from utils.storage import Storage
from task import check_subscriptions
import asyncio
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    handlers=[
        logging.FileHandler("bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

async def main():
    bot = Bot(token=TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    storage = Storage()

    # Инициализируем базу данных
    await storage.init()
    logger.info("База данных успешно инициализирована")

    # Подключаем middleware
    dp.update.middleware(StorageMiddleware(storage))
    logger.info("Middleware успешно подключён")

    # Регистрируем роутеры (admin первым для приоритета)
    dp.include_router(admin.router)
    dp.include_router(user.router)
    logger.info("Роутеры успешно зарегистрированы")

    # Запускаем фоновую задачу проверки подписок
    asyncio.create_task(check_subscriptions(bot, storage))
    logger.info("Фоновая задача проверки подписок запущена")

    # Запускаем бота
    try:
        logger.info("Запуск polling бота")
        await dp.start_polling(bot)
    finally:
        logger.info("Закрытие сессии бота")
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
