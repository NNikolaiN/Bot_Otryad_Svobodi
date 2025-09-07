import aiosqlite
import json
from typing import List, Dict, Any, Optional
import time
import logging
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init_db(self) -> None:
        """
        Инициализирует базу данных и создаёт таблицы, если они не существуют.
        Также добавляет недостающие столбцы в существующие таблицы.
        """
        async with aiosqlite.connect(self.db_path) as db:
            # Создаём таблицу users, если она не существует
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    joined REAL NOT NULL,
                    username TEXT
                )
            """)
            # Проверяем и добавляем недостающие столбцы
            cursor = await db.execute("PRAGMA table_info(users)")
            columns = [col[1] for col in await cursor.fetchall()]
            if "referral_code" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN referral_code TEXT")
                await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_referral_code ON users(referral_code)")
                logger.info("Добавлен столбец referral_code и уникальный индекс в таблицу users")
            if "is_referral_active" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN is_referral_active BOOLEAN DEFAULT 0")
                logger.info("Добавлен столбец is_referral_active в таблицу users")
            if "parent_id" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN parent_id TEXT")
                logger.info("Добавлен столбец parent_id в таблицу users")
            if "bonuses" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN bonuses INTEGER DEFAULT 0")
                logger.info("Добавлен столбец bonuses в таблицу users")
            if "expires_at" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN expires_at REAL")
                logger.info("Добавлен столбец expires_at в таблицу users")

            # Создаём остальные таблицы
            await db.execute("""
                CREATE TABLE IF NOT EXISTS buttons (
                    name TEXT PRIMARY KEY,
                    data JSON NOT NULL,
                    active BOOLEAN NOT NULL DEFAULT 1
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS receipts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    file_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    subscription_type TEXT
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS receipt_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    timestamp REAL NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS referrals (
                    user_id TEXT PRIMARY KEY,
                    referrer_id TEXT NOT NULL,
                    joined REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id),
                    FOREIGN KEY (referrer_id) REFERENCES users(user_id)
                )
            """)
            await db.commit()
            logger.info("База данных успешно инициализирована")

    @asynccontextmanager
    async def get_connection(self):
        """Контекстный менеджер для соединений с базой данных."""
        logger.debug(f"Открытие соединения с {self.db_path}")
        conn = await aiosqlite.connect(self.db_path)
        try:
            logger.debug("Соединение открыто успешно")
            yield conn
        finally:
            logger.debug("Закрытие соединения")
            await conn.close()

    async def set_subscription_expiry(self, user_id: int, expires_at: Optional[float]) -> bool:
        """
        Устанавливает время истечения подписки для пользователя.

        Args:
            user_id (int): ID пользователя.
            expires_at (Optional[float]): Время истечения подписки (Unix timestamp) или None для бесконечной подписки.

        Returns:
            bool: True, если обновление успешно, False, если пользователь не найден.
        """
        async with self.get_connection() as db:
            # Проверяем существование пользователя
            cursor = await db.execute(
                "SELECT user_id FROM users WHERE user_id = ?",
                (str(user_id),)
            )
            if not await cursor.fetchone():
                logger.warning(f"Пользователь {user_id} не найден в таблице users при попытке установить expires_at")
                return False

            # Обновляем expires_at
            cursor = await db.execute(
                """
                UPDATE users SET expires_at = ? WHERE user_id = ?
                """,
                (expires_at, str(user_id))
            )
            await db.commit()
            rows_affected = cursor.rowcount
            if rows_affected > 0:
                logger.debug(f"Установлено время истечения подписки {expires_at} для пользователя {user_id}")
                return True
            else:
                logger.warning(f"Не удалось обновить expires_at для пользователя {user_id}: затронуто 0 строк")
                return False

    async def get_users_with_expiring_subscriptions(self, days_left: int) -> List[Dict[str, Any]]:
        """Получает пользователей, у которых подписка истекает через указанное количество дней."""
        async with self.get_connection() as db:
            current_time = time.time()
            target_time_min = current_time + (days_left - 1) * 24 * 3600
            target_time_max = current_time + days_left * 24 * 3600
            cursor = await db.execute(
                """
                SELECT user_id, username, expires_at
                FROM users
                WHERE expires_at IS NOT NULL
                AND expires_at >= ? AND expires_at <= ?
                AND expires_at > ?
                """,
                (target_time_min, target_time_max, current_time)
            )
            rows = await cursor.fetchall()
            return [
                {
                    "user_id": int(row[0]),
                    "username": row[1],
                    "expires_at": row[2]
                }
                for row in rows
            ]

    async def get_expired_subscriptions(self) -> List[Dict[str, Any]]:
        """Получает пользователей с истёкшей подпиской."""
        async with self.get_connection() as db:
            current_time = time.time()
            cursor = await db.execute(
                """
                SELECT user_id, username, expires_at
                FROM users
                WHERE expires_at IS NOT NULL
                AND expires_at <= ?
                """,
                (current_time,)
            )
            rows = await cursor.fetchall()
            return [
                {
                    "user_id": int(row[0]),
                    "username": row[1],
                    "expires_at": row[2]
                }
                for row in rows
            ]

    async def add_referral(self, user_id: int, referrer_id: int, timestamp: float) -> None:
        """Добавляет запись о реферале."""
        async with self.get_connection() as db:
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
        """Получить список рефералов пользователя."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT user_id, joined FROM referrals WHERE referrer_id = ?",
                (str(referrer_id),)
            )
            rows = await cursor.fetchall()
            return [{"user_id": int(row[0]), "joined": row[1]} for row in rows]

    async def get_referrals_count(self, referrer_id: int) -> int:
        """Получить количество рефералов пользователя."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM referrals WHERE referrer_id = ?",
                (str(referrer_id),)
            )
            count = await cursor.fetchone()
            return count[0]

    async def get_subscribed_referrals_count(self, referrer_id: int) -> int:
        """Получает количество рефералов с одобренной подпиской."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                """
                SELECT COUNT(DISTINCT r.user_id)
                FROM referrals r
                JOIN receipts rc ON r.user_id = rc.user_id
                WHERE r.referrer_id = ? AND rc.status = 'approved'
                """,
                (str(referrer_id),)
            )
            count = await cursor.fetchone()
            return count[0]

    async def get_top_referrers(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Получить топ рефералов по количеству приглашённых."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                """
                SELECT r.referrer_id, u.username, COUNT(r.user_id) as referral_count
                FROM referrals r
                JOIN users u ON r.referrer_id = u.user_id
                GROUP BY r.referrer_id, u.username
                ORDER BY referral_count DESC
                LIMIT ?
                """,
                (limit,)
            )
            rows = await cursor.fetchall()
            return [
                {
                    "referrer_id": int(row[0]),
                    "username": row[1],
                    "referral_count": row[2]
                } for row in rows
            ]

    async def add_bonus(self, user_id: int, bonus: int) -> None:
        """Добавить бонусы пользователю."""
        async with self.get_connection() as db:
            await db.execute(
                """
                UPDATE users SET bonuses = bonuses + ? WHERE user_id = ?
                """,
                (bonus, str(user_id))
            )
            await db.commit()
            logger.debug(f"Добавлено {bonus} бонусов пользователю {user_id}")

    async def get_bonuses(self, user_id: int) -> int:
        """Получить количество бонусов пользователя."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT bonuses FROM users WHERE user_id = ?",
                (str(user_id),)
            )
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def set_referral_code(self, user_id: int, referral_code: str) -> None:
        """Установить реферальный код для пользователя."""
        async with self.get_connection() as db:
            await db.execute(
                """
                UPDATE users SET referral_code = ? WHERE user_id = ?
                """,
                (referral_code, str(user_id))
            )
            await db.commit()
            logger.debug(f"Установлен реферальный код {referral_code} для пользователя {user_id}")

    async def activate_referral_program(self, user_id: int) -> None:
        """Активировать реферальную программу для пользователя."""
        async with self.get_connection() as db:
            await db.execute(
                """
                UPDATE users SET is_referral_active = 1 WHERE user_id = ?
                """,
                (str(user_id),)
            )
            await db.commit()
            logger.debug(f"Активирована реферальная программа для пользователя {user_id}")

    async def get_user_by_referral_code(self, referral_code: str) -> Optional[Dict[str, Any]]:
        """Получить пользователя по реферальному коду."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT user_id, username, joined, is_referral_active FROM users WHERE referral_code = ?",
                (referral_code,)
            )
            row = await cursor.fetchone()
            if row:
                return {
                    "user_id": int(row[0]),
                    "username": row[1],
                    "joined": row[2],
                    "is_referral_active": bool(row[3])
                }
            return None

    async def get_buttons(self) -> Dict[str, Dict]:
        """Получить все кнопки из базы данных."""
        async with self.get_connection() as db:
            cursor = await db.execute("SELECT name, data, active FROM buttons")
            rows = await cursor.fetchall()
            buttons = {}
            for name, data, active in rows:
                button_data = json.loads(data)
                button_data["active"] = bool(active)
                buttons[name] = button_data
            return buttons

    async def get_button(self, name: str) -> Optional[Dict]:
        """Получить конкретную кнопку по имени."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT data, active FROM buttons WHERE name = ?",
                (name,)
            )
            row = await cursor.fetchone()
            if row:
                data = json.loads(row[0])
                data["active"] = bool(row[1])
                return data
            return None

    async def update_button(self, name: str, button_data: Dict) -> None:
        """Обновить или вставить кнопку в базе данных."""
        async with self.get_connection() as db:
            active = button_data.get("active", True)
            data = {k: v for k, v in button_data.items() if k != "active"}
            await db.execute(
                """
                INSERT OR REPLACE INTO buttons (name, data, active)
                VALUES (?, ?, ?)
                """,
                (name, json.dumps(data), active)
            )
            await db.commit()

    async def get_users(self) -> Dict[str, Dict]:
        """Получить всех пользователей из базы данных."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                """
                SELECT user_id, joined, username, referral_code, parent_id, bonuses, is_referral_active, expires_at
                FROM users
                """
            )
            rows = await cursor.fetchall()
            return {
                row[0]: {
                    "joined": row[1],
                    "username": row[2],
                    "referral_code": row[3],
                    "parent_id": row[4],
                    "bonuses": row[5],
                    "is_referral_active": bool(row[6]),
                    "expires_at": row[7]
                } for row in rows
            }

    async def add_user(self, user_id: int, username: Optional[str] = None, referral_code: Optional[str] = None, parent_id: Optional[str] = None) -> None:
        """Добавить нового пользователя в базу данных."""
        async with self.get_connection() as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO users (user_id, joined, username, referral_code, parent_id, bonuses, is_referral_active, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(user_id), time.time(), username, referral_code, parent_id, 0, 0, None)
            )
            await db.commit()
            logger.debug(f"Добавлен пользователь {user_id} с именем {username}, реферальный код {referral_code}")

    async def add_receipt(self, user_id: int, file_id: str, file_type: str, subscription_type: Optional[str] = None) -> None:
        """Добавить новый чек в базу данных."""
        async with self.get_connection() as db:
            await db.execute(
                """
                INSERT INTO receipts (user_id, file_id, type, status, timestamp, subscription_type)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (str(user_id), file_id, file_type, "pending", time.time(), subscription_type)
            )
            await db.commit()

    async def get_receipts(self) -> List[Dict]:
        """Получить все чеки из базы данных."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT user_id, file_id, type, status, timestamp, subscription_type FROM receipts"
            )
            rows = await cursor.fetchall()
            return [
                {
                    "user_id": int(row[0]),
                    "file_id": row[1],
                    "type": row[2],
                    "status": row[3],
                    "timestamp": row[4],
                    "subscription_type": row[5]
                }
                for row in rows
            ]

    async def update_receipt_status(self, user_id: int, file_id: str, status: str) -> None:
        """Обновить статус чека."""
        async with self.get_connection() as db:
            await db.execute(
                """
                UPDATE receipts
                SET status = ?
                WHERE user_id = ? AND file_id = ?
                """,
                (status, str(user_id), file_id)
            )
            await db.commit()

    async def add_receipt_history(self, user_id: int, timestamp: float) -> None:
        """Добавляет временную метку чека в историю."""
        async with self.get_connection() as db:
            await db.execute(
                "INSERT INTO receipt_history (user_id, timestamp) VALUES (?, ?)",
                (str(user_id), timestamp)
            )
            await db.commit()

    async def get_receipt_history(self, user_id: int) -> List[float]:
        """Получает историю чеков для пользователя."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT timestamp FROM receipt_history WHERE user_id = ?",
                (str(user_id),)
            )
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    async def clean_receipt_history(self, user_id: int) -> None:
        """Удаляет старые записи истории чеков (старше 2 часов)."""
        async with self.get_connection() as db:
            threshold = time.time() - 7200
            await db.execute(
                "DELETE FROM receipt_history WHERE user_id = ? AND timestamp < ?",
                (str(user_id), threshold)
            )
            await db.commit()

    async def add_message_to_button(self, button_name: str, message_data: Dict) -> None:
        """Добавить сообщение к списку сообщений кнопки."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT data, active FROM buttons WHERE name = ?",
                (button_name,)
            )
            row = await cursor.fetchone()
            if row:
                data = json.loads(row[0])
                active = row[1]
            else:
                data = {"messages": [], "inline_buttons": [], "inline_messages": {}}
                active = True

            data["messages"].append(message_data)
            await db.execute(
                """
                INSERT OR REPLACE INTO buttons (name, data, active)
                VALUES (?, ?, ?)
                """,
                (button_name, json.dumps(data), active)
            )
            await db.commit()

    async def remove_message_from_button(self, button_name: str, index: int) -> None:
        """Удалить сообщение из списка сообщений кнопки по индексу."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT data, active FROM buttons WHERE name = ?",
                (button_name,)
            )
            row = await cursor.fetchone()
            if row:
                data = json.loads(row[0])
                active = row[1]
                if 0 <= index < len(data["messages"]):
                    data["messages"].pop(index)
                    await db.execute(
                        """
                        INSERT OR REPLACE INTO buttons (name, data, active)
                        VALUES (?, ?, ?)
                        """,
                        (button_name, json.dumps(data), active)
                    )
                    await db.commit()

    async def get_inline_buttons(self, button_name: str) -> List[Dict[str, Any]]:
        """Получить инлайн-кнопки для конкретной кнопки."""
        button_data = await self.get_button(button_name)
        return button_data.get("inline_buttons", []) if button_data else []

    async def get_inline_message(self, button_name: str, callback_data: str) -> Dict[str, Any]:
        """Получить сообщение для инлайн-кнопки по callback_data."""
        button_data = await self.get_button(button_name)
        if button_data and "inline_messages" in button_data:
            return button_data["inline_messages"].get(callback_data, {})
        return {}

    async def update_inline_message(self, button_name: str, callback_data: str, message_data: Dict[str, Any]) -> None:
        """Обновить сообщение для инлайн-кнопки."""
        async with self.get_connection() as db:
            cursor = await db.execute(
                "SELECT data, active FROM buttons WHERE name = ?",
                (button_name,)
            )
            row = await cursor.fetchone()
            if row:
                data = json.loads(row[0])
                active = row[1]
            else:
                data = {"messages": [], "inline_buttons": [], "inline_messages": {}}
                active = True

            data["inline_messages"][callback_data] = message_data
            await db.execute(
                """
                INSERT OR REPLACE INTO buttons (name, data, active)
                VALUES (?, ?, ?)
                """,
                (button_name, json.dumps(data), active)
            )
            await db.commit()