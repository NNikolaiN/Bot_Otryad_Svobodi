import logging
import json
from typing import List, Dict, Any, Optional
from database.db import Database
import time

logger = logging.getLogger(__name__)

class Storage:
    """
    Класс для работы с хранилищем данных, взаимодействует с базой данных через Database.
    """
    def __init__(self, db_path: str = "bot.db") -> None:
        """
        Инициализация хранилища.

        Args:
            db_path (str): Путь к файлу базы данных SQLite. По умолчанию "bot.db".
        """
        self.db = Database(db_path)

    async def init(self) -> None:
        """
        Инициализирует хранилище, настраивая базу данных.
        """
        await self.db.init_db()

    async def set_subscription_expiry(self, user_id: int, expires_at: Optional[float]) -> bool:
        """
        Устанавливает время истечения подписки для пользователя.

        Args:
            user_id (int): ID пользователя.
            expires_at (Optional[float]): Время истечения подписки (Unix timestamp) или None для бесконечной подписки.

        Returns:
            bool: True, если обновление успешно, False, если пользователь не найден или обновление не удалось.
        """
        success = await self.db.set_subscription_expiry(user_id, expires_at)
        if not success:
            logger.error(f"Не удалось установить время истечения подписки {expires_at} для пользователя {user_id}")
        return success

    async def get_users_with_expiring_subscriptions(self, days_left: int) -> List[Dict[str, Any]]:
        """
        Получает пользователей, у которых подписка истекает через указанное количество дней.

        Args:
            days_left (int): Количество дней до истечения подписки.

        Returns:
            List[Dict[str, Any]]: Список пользователей с истекающей подпиской.
        """
        return await self.db.get_users_with_expiring_subscriptions(days_left)

    async def get_expired_subscriptions(self) -> List[Dict[str, Any]]:
        """
        Получает пользователей с истёкшей подпиской.

        Returns:
            List[Dict[str, Any]]: Список пользователей с истёкшей подпиской.
        """
        return await self.db.get_expired_subscriptions()

    async def add_referral(self, user_id: int, referrer_id: int) -> None:
        """
        Добавляет запись о реферале в базу данных.

        Args:
            user_id (int): ID пользователя-реферала.
            referrer_id (int): ID пользователя, который пригласил.
        """
        timestamp = time.time()
        async with self.db.get_connection() as db:
            await db.execute(
                """
                INSERT INTO referrals (user_id, referrer_id, joined)
                VALUES (?, ?, ?)
                """,
                (str(user_id), str(referrer_id), timestamp)
            )
            await db.commit()
            logger.debug(f"Добавлен реферал: пользователь {user_id} приглашён {referrer_id}")

    async def get_referrals(self, referrer_id: int) -> List[Dict[str, Any]]:
        """
        Получает список рефералов для указанного пользователя.

        Args:
            referrer_id (int): ID пользователя-реферера.

        Returns:
            List[Dict[str, Any]]: Список словарей с информацией о рефералах.
        """
        return await self.db.get_referrals(referrer_id)

    async def get_referrals_count(self, referrer_id: int) -> int:
        """
        Получает количество рефералов для пользователя.

        Args:
            referrer_id (int): ID пользователя-реферера.

        Returns:
            int: Количество рефералов.
        """
        return await self.db.get_referrals_count(referrer_id)

    async def get_subscribed_referrals_count(self, referrer_id: int) -> int:
        """
        Получает количество рефералов с активной подпиской.

        Args:
            referrer_id (int): ID пользователя-реферера.

        Returns:
            int: Количество рефералов с подпиской.
        """
        return await self.db.get_subscribed_referrals_count(referrer_id)

    async def get_top_referrers(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Получает топ рефералов по количеству приглашённых.

        Args:
            limit (int): Максимальное количество записей. По умолчанию 10.

        Returns:
            List[Dict[str, Any]]: Список топ-рефереров.
        """
        return await self.db.get_top_referrers(limit)

    async def add_bonus(self, user_id: int, bonus: int) -> None:
        """
        Добавляет бонусы пользователю.

        Args:
            user_id (int): ID пользователя.
            bonus (int): Количество бонусов.
        """
        await self.db.add_bonus(user_id, bonus)

    async def get_bonuses(self, user_id: int) -> int:
        """
        Получает количество бонусов пользователя.

        Args:
            user_id (int): ID пользователя.

        Returns:
            int: Количество бонусов.
        """
        return await self.db.get_bonuses(user_id)

    async def set_referral_code(self, user_id: int, referral_code: str) -> None:
        """
        Устанавливает реферальный код для пользователя.

        Args:
            user_id (int): ID пользователя.
            referral_code (str): Реферальный код.
        """
        await self.db.set_referral_code(user_id, referral_code)

    async def activate_referral_program(self, user_id: int) -> None:
        """
        Активирует реферальную программу для пользователя.

        Args:
            user_id (int): ID пользователя.
        """
        await self.db.activate_referral_program(user_id)

    async def get_user_by_referral_code(self, referral_code: str) -> Optional[Dict[str, Any]]:
        """
        Находит пользователя по реферальному коду.

        Args:
            referral_code (str): Реферальный код.

        Returns:
            Optional[Dict[str, Any]]: Информация о пользователе или None.
        """
        return await self.db.get_user_by_referral_code(referral_code)

    async def get_username(self, user_id: int) -> Optional[str]:
        """
        Получает имя пользователя по его ID.

        Args:
            user_id (int): ID пользователя.

        Returns:
            Optional[str]: Имя пользователя или None, если пользователь не найден.
        """
        users = await self.get_users()
        user = users.get(str(user_id))
        return user.get("username") if user else None

    async def get_buttons(self) -> Dict[str, Dict]:
        """
        Получает все кнопки из базы данных.

        Returns:
            Dict[str, Dict]: Словарь с данными кнопок.
        """
        return await self.db.get_buttons()

    async def get_users(self) -> Dict[str, Dict]:
        """
        Получает всех пользователей из базы данных.

        Returns:
            Dict[str, Dict]: Словарь с данными пользователей.
        """
        return await self.db.get_users()

    async def add_user(self, user_id: int, username: Optional[str] = None, referral_code: Optional[str] = None, parent_id: Optional[str] = None) -> None:
        """
        Добавляет нового пользователя в базу данных.

        Args:
            user_id (int): ID пользователя.
            username (Optional[str]): Имя пользователя.
            referral_code (Optional[str]): Реферальный код.
            parent_id (Optional[str]): ID реферера.
        """
        await self.db.add_user(user_id, username, referral_code, parent_id)

    async def add_receipt(self, user_id: int, file_id: str, file_type: str, subscription_type: Optional[str] = None) -> None:
        """
        Добавляет новый чек в базу данных.

        Args:
            user_id (int): ID пользователя.
            file_id (str): ID файла чека.
            file_type (str): Тип файла (photo/document).
            subscription_type (Optional[str]): Тип подписки (month/forever).
        """
        await self.db.add_receipt(user_id, file_id, file_type, subscription_type)

    async def add_receipt_history(self, user_id: int, timestamp: float) -> None:
        """
        Добавляет временную метку чека в историю.

        Args:
            user_id (int): ID пользователя.
            timestamp (float): Временная метка.
        """
        await self.db.add_receipt_history(user_id, timestamp)

    async def get_receipt_history(self, user_id: int) -> List[float]:
        """
        Получает историю чеков для пользователя.

        Args:
            user_id (int): ID пользователя.

        Returns:
            List[float]: Список временных меток чеков.
        """
        return await self.db.get_receipt_history(user_id)

    async def clean_receipt_history(self, user_id: int) -> None:
        """
        Удаляет старые записи истории чеков (старше 2 часов).

        Args:
            user_id (int): ID пользователя.
        """
        await self.db.clean_receipt_history(user_id)

    async def update_button(self, button_name: str, button_data: Dict) -> None:
        """
        Обновляет или добавляет кнопку в базе данных.

        Args:
            button_name (str): Название кнопки.
            button_data (Dict): Данные кнопки.
        """
        await self.db.update_button(button_name, button_data)

    async def add_message_to_button(self, button_name: str, message_data: Dict) -> None:
        """
        Добавляет сообщение к списку сообщений кнопки.

        Args:
            button_name (str): Название кнопки.
            message_data (Dict): Данные сообщения.
        """
        await self.db.add_message_to_button(button_name, message_data)

    async def remove_message_from_button(self, button_name: str, index: int) -> None:
        """
        Удаляет сообщение из списка сообщений кнопки по индексу.

        Args:
            button_name (str): Название кнопки.
            index (int): Индекс сообщения.
        """
        await self.db.remove_message_from_button(button_name, index)

    async def remove_button(self, button_name: str) -> None:
        """
        Удаляет кнопку из базы данных.

        Args:
            button_name (str): Название кнопки.
        """
        async with self.db.get_connection() as db:
            await db.execute(
                "DELETE FROM buttons WHERE name = ?",
                (button_name,)
            )
            await db.commit()
            logger.info(f"Кнопка {button_name} удалена из базы данных")

    async def get_receipts(self) -> List[Dict]:
        """
        Получает все чеки из базы данных.

        Returns:
            List[Dict]: Список чеков.
        """
        return await self.db.get_receipts()

    async def update_receipt_status(self, user_id: int, file_id: str, status: str) -> None:
        """
        Обновляет статус чека.

        Args:
            user_id (int): ID пользователя.
            file_id (str): ID файла чека.
            status (str): Новый статус.
        """
        await self.db.update_receipt_status(user_id, file_id, status)

    async def get_inline_buttons(self, button_name: str) -> List[Dict[str, Any]]:
        """
        Получает инлайн-кнопки для указанной кнопки.

        Args:
            button_name (str): Название кнопки.

        Returns:
            List[Dict[str, Any]]: Список инлайн-кнопок.
        """
        return await self.db.get_inline_buttons(button_name)

    async def get_inline_message(self, button_name: str, callback_data: str) -> Dict[str, Any]:
        """
        Получает сообщение для инлайн-кнопки по callback_data.

        Args:
            button_name (str): Название кнопки.
            callback_data (str): Callback-данные кнопки.

        Returns:
            Dict[str, Any]: Данные сообщения.
        """
        return await self.db.get_inline_message(button_name, callback_data)

    async def update_inline_message(self, button_name: str, callback_data: str, message_data: Dict[str, Any]) -> None:
        """
        Обновляет сообщение для инлайн-кнопки.

        Args:
            button_name (str): Название кнопки.
            callback_data (str): Callback-данные кнопки.
            message_data (Dict[str, Any]): Данные сообщения.
        """
        await self.db.update_inline_message(button_name, callback_data, message_data)

    async def get_active_payments(self) -> int:
        """
        Получает количество активных оплат (receipts с status 'approved').

        Returns:
            int: Количество активных оплат.
        """
        receipts = await self.db.get_receipts()
        return sum(1 for r in receipts if r["status"] == "approved")

    async def get_expired_payments(self) -> int:
        """
        Получает количество истёкших подписок (receipts старше 30 дней).

        Returns:
            int: Количество истёкших подписок.
        """
        receipts = await self.db.get_receipts()
        current_time = time.time()
        return sum(1 for r in receipts if r["status"] == "approved" and current_time - r["timestamp"] > 30 * 24 * 3600)

    async def get_restored_payments(self) -> int:
        """
        Получает количество восстановленных подписок (примерная логика).

        Returns:
            int: Количество восстановленных подписок.
        """
        receipts = await self.db.get_receipts()
        return sum(1 for r in receipts if r["status"] == "approved" and r.get("subscription_type") == "forever")

    async def get_receipt_message(self, action: str) -> str:
        """
        Получает кастомное сообщение для уведомления пользователя.

        Args:
            action (str): Тип действия ('approve' или 'reject').

        Returns:
            str: Текст сообщения или запасной вариант, если не задано.
        """
        if action == "approve":
            # Для approve используем сообщения из buttons
            buttons = await self.get_buttons()
            approve_messages = buttons.get("receipt_approve_message", {}).get("messages", [])
            if approve_messages:
                # Возвращаем первое текстовое сообщение для обратной совместимости
                for msg in approve_messages:
                    if msg.get("type") == "text":
                        return msg.get("content", "")
            # Если нет сообщений, возвращаем запасной вариант
            logger.warning(f"Сообщение для действия 'approve' не найдено, используется запасной вариант")
            return "Ваш чек одобрен, {username}. Тип подписки: {subscription_type}"
        else:  # action == "reject"
            # Для reject возвращаем hardcoded сообщение
            logger.debug("Используется hardcoded сообщение для отклонения чека")
            return "<b>Ваш чек отклонен</b>"