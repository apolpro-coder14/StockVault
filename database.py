import sqlite3
from pathlib import Path

import theme
from theme import DEFAULT_CATEGORIES, format_money, format_quantity, now_timestamp


class Database:
    """Cross-platform SQLite database with automatic schema migration."""

    def __init__(self, db_path=None):
        self.db_path = Path(db_path) if db_path else theme.DB_PATH
        self._init_tables()

    def _connect(self):
        return sqlite3.connect(str(self.db_path))

    def _init_tables(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    avatar_path TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    quantity REAL NOT NULL,
                    unit TEXT NOT NULL DEFAULT 'pcs',
                    category TEXT NOT NULL DEFAULT 'General',
                    buy_price REAL NOT NULL DEFAULT 0.0,
                    sell_price REAL NOT NULL DEFAULT 0.0,
                    created_at TEXT NOT NULL DEFAULT '',
                    image_path TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS product_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

            # Safe schema migrations
            user_cols = {
                row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()
            }
            if "avatar_path" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN avatar_path TEXT")

            prod_cols = {
                row[1] for row in conn.execute("PRAGMA table_info(products)").fetchall()
            }
            if "unit" not in prod_cols:
                conn.execute(
                    "ALTER TABLE products ADD COLUMN unit TEXT NOT NULL DEFAULT 'pcs'"
                )
            if "category" not in prod_cols:
                conn.execute(
                    "ALTER TABLE products ADD COLUMN category TEXT NOT NULL DEFAULT 'General'"
                )
            if "buy_price" not in prod_cols:
                conn.execute(
                    "ALTER TABLE products ADD COLUMN buy_price REAL NOT NULL DEFAULT 0.0"
                )
            if "sell_price" not in prod_cols:
                conn.execute(
                    "ALTER TABLE products ADD COLUMN sell_price REAL NOT NULL DEFAULT 0.0"
                )
            if "created_at" not in prod_cols:
                conn.execute(
                    "ALTER TABLE products ADD COLUMN created_at TEXT NOT NULL DEFAULT ''"
                )
            conn.execute(
                "UPDATE products SET created_at = ? WHERE created_at IS NULL OR created_at = ''",
                (now_timestamp(),),
            )

            cat_count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
            if cat_count == 0:
                for cat in DEFAULT_CATEGORIES:
                    conn.execute(
                        "INSERT OR IGNORE INTO categories (name) VALUES (?)", (cat,)
                    )

    # --- Settings ---
    def get_setting(self, key, default=None):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        return row[0] if row else default

    def set_setting(self, key, value):
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # --- Users ---
    def create_user(self, username, password):
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO users (username, password) VALUES (?, ?)",
                    (username, password),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def verify_user(self, username, password):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT password FROM users WHERE username = ?", (username,)
            ).fetchone()
        return row is not None and row[0] == password

    def user_exists(self, username):
        if not username:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM users WHERE username = ?", (username,)
            ).fetchone()
        return row is not None

    def update_username(self, old_username, new_username):
        try:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT id FROM users WHERE LOWER(username) = LOWER(?) AND username != ?",
                    (new_username, old_username),
                ).fetchone()
                if existing:
                    return False
                conn.execute(
                    "UPDATE users SET username = ? WHERE username = ?",
                    (new_username, old_username),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def update_password(self, username, old_password, new_password):
        if not self.verify_user(username, old_password):
            return False
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET password = ? WHERE username = ?",
                (new_password, username),
            )
        return True

    def get_user_avatar(self, username):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT avatar_path FROM users WHERE username = ?", (username,)
            ).fetchone()
        return row[0] if row else None

    def set_user_avatar(self, username, avatar_path):
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET avatar_path = ? WHERE username = ?",
                (avatar_path, username),
            )

    # --- Categories ---
    def get_categories(self):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM categories ORDER BY LOWER(name) ASC"
            ).fetchall()
        return [r[0] for r in rows]

    def add_category(self, name):
        clean = name.strip()
        if not clean:
            return False
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT name FROM categories WHERE LOWER(name) = LOWER(?)", (clean,)
            ).fetchone()
            if existing:
                return existing[0]
            conn.execute("INSERT INTO categories (name) VALUES (?)", (clean,))
        return clean

    def rename_category(self, old_name, new_name):
        clean = new_name.strip()
        if not clean or clean == old_name:
            return False
        try:
            with self._connect() as conn:
                conflict = conn.execute(
                    "SELECT id FROM categories WHERE LOWER(name) = LOWER(?) AND name != ?",
                    (clean, old_name),
                ).fetchone()
                if conflict:
                    return False
                conn.execute(
                    "UPDATE categories SET name = ? WHERE name = ?",
                    (clean, old_name),
                )
                conn.execute(
                    "UPDATE products SET category = ? WHERE category = ?",
                    (clean, old_name),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_category(self, name):
        if name.strip().lower() == "general":
            return False
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO categories (name) VALUES ('General')")
            conn.execute(
                "UPDATE products SET category = 'General' WHERE LOWER(category) = LOWER(?)",
                (name,),
            )
            conn.execute(
                "DELETE FROM categories WHERE LOWER(name) = LOWER(?)", (name,)
            )
        return True

    # --- Products & History ---
    def _log_history(self, conn, product_id, action, details):
        conn.execute(
            "INSERT INTO product_history (product_id, action, details, created_at) "
            "VALUES (?, ?, ?, ?)",
            (product_id, action, details, now_timestamp()),
        )

    def get_product_history(self, product_id):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT action, details, created_at FROM product_history "
                "WHERE product_id = ? ORDER BY id DESC",
                (product_id,),
            ).fetchall()
        return [
            {"action": r[0], "details": r[1], "created_at": r[2]}
            for r in rows
        ]

    def get_products(self):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, quantity, unit, category, buy_price, sell_price, created_at, image_path "
                "FROM products ORDER BY LOWER(name) ASC"
            ).fetchall()
        return [
            {
                "id": r[0],
                "name": r[1],
                "quantity": float(r[2]),
                "unit": r[3] or "pcs",
                "category": r[4] or "General",
                "buy_price": float(r[5] or 0.0),
                "sell_price": float(r[6] or 0.0),
                "created_at": r[7] or "",
                "image_path": r[8],
            }
            for r in rows
        ]

    def add_product(
        self,
        name,
        quantity,
        unit="pcs",
        category="General",
        buy_price=0.0,
        sell_price=0.0,
        image_path=None,
    ):
        qty = round(float(quantity), 2)
        b_price = round(float(buy_price), 2)
        s_price = round(float(sell_price), 2)
        ts = now_timestamp()

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, quantity, unit, buy_price, sell_price, image_path "
                "FROM products WHERE LOWER(name) = LOWER(?)",
                (name,),
            ).fetchone()
            if existing:
                pid = existing[0]
                old_qty = float(existing[1])
                new_qty = round(old_qty + qty, 2)
                new_img = image_path if image_path else existing[5]
                conn.execute(
                    "UPDATE products SET quantity = ?, unit = ?, category = ?, "
                    "buy_price = ?, sell_price = ?, image_path = ? WHERE id = ?",
                    (new_qty, unit, category, b_price, s_price, new_img, pid),
                )
                details = (
                    f"Stock: {format_quantity(old_qty, existing[2])} → {format_quantity(new_qty, unit)}  |  "
                    f"Buy: {format_money(b_price)}  ·  Sell: {format_money(s_price)}"
                )
                self._log_history(conn, pid, "Restocked", details)
            else:
                cur = conn.execute(
                    "INSERT INTO products (name, quantity, unit, category, buy_price, sell_price, created_at, image_path) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (name, qty, unit, category, b_price, s_price, ts, image_path),
                )
                pid = cur.lastrowid
                details = (
                    f"Initial stock: {format_quantity(qty, unit)}  |  "
                    f"Buy: {format_money(b_price)}  ·  Sell: {format_money(s_price)}"
                )
                self._log_history(conn, pid, "Created", details)

    def update_product(
        self, product_id, name, quantity, unit, category, buy_price, sell_price, image_path
    ):
        qty = round(float(quantity), 2)
        b_price = round(float(buy_price), 2)
        s_price = round(float(sell_price), 2)
        try:
            with self._connect() as conn:
                conflict = conn.execute(
                    "SELECT id FROM products WHERE LOWER(name) = LOWER(?) AND id != ?",
                    (name, product_id),
                ).fetchone()
                if conflict:
                    return False

                old = conn.execute(
                    "SELECT name, quantity, unit, category, buy_price, sell_price, image_path "
                    "FROM products WHERE id = ?",
                    (product_id,),
                ).fetchone()

                conn.execute(
                    "UPDATE products SET name = ?, quantity = ?, unit = ?, category = ?, "
                    "buy_price = ?, sell_price = ?, image_path = ? WHERE id = ?",
                    (name, qty, unit, category, b_price, s_price, image_path, product_id),
                )

                if old:
                    changes = []
                    if old[0] != name:
                        changes.append(f"Name: {old[0]} → {name}")
                    if float(old[1]) != qty or old[2] != unit:
                        changes.append(
                            f"Stock: {format_quantity(old[1], old[2])} → {format_quantity(qty, unit)}"
                        )
                    if old[3] != category:
                        changes.append(f"Category: {old[3]} → {category}")
                    if round(float(old[4] or 0.0), 2) != b_price:
                        changes.append(
                            f"Buy Price: {format_money(old[4] or 0.0)} → {format_money(b_price)}"
                        )
                    if round(float(old[5] or 0.0), 2) != s_price:
                        changes.append(
                            f"Sell Price: {format_money(old[5] or 0.0)} → {format_money(s_price)}"
                        )
                    if old[6] != image_path:
                        changes.append("Photo updated")
                    if changes:
                        self._log_history(conn, product_id, "Edited", "  |  ".join(changes))
            return True
        except sqlite3.IntegrityError:
            return False

    def adjust_quantity(self, product_id, direction):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT quantity, unit FROM products WHERE id = ?", (product_id,)
            ).fetchone()
            if row is None:
                return
            old_qty = float(row[0])
            unit = row[1] or "pcs"
            step = 0.5 if unit == "kg" else 1.0
            new_qty = max(0.0, round(old_qty + (step * direction), 2))
            if new_qty == old_qty:
                return
            conn.execute(
                "UPDATE products SET quantity = ? WHERE id = ?",
                (new_qty, product_id),
            )
            self._log_history(
                conn,
                product_id,
                "Stock Adjusted",
                f"{format_quantity(old_qty, unit)} → {format_quantity(new_qty, unit)}",
            )

    def delete_product(self, product_id):
        with self._connect() as conn:
            conn.execute("DELETE FROM product_history WHERE product_id = ?", (product_id,))
            conn.execute("DELETE FROM products WHERE id = ?", (product_id,))

    def get_used_image_paths(self):
        with self._connect() as conn:
            prod_imgs = [
                r[0]
                for r in conn.execute(
                    "SELECT image_path FROM products WHERE image_path IS NOT NULL"
                ).fetchall()
            ]
            user_imgs = [
                r[0]
                for r in conn.execute(
                    "SELECT avatar_path FROM users WHERE avatar_path IS NOT NULL"
                ).fetchall()
            ]
        return prod_imgs + user_imgs

    def normalize_image_paths(self):
        """Converts any absolute or backslash image paths in DB into portable 'images/<name>'."""
        with self._connect() as conn:
            for table, col in (("products", "image_path"), ("users", "avatar_path")):
                rows = conn.execute(
                    f"SELECT id, {col} FROM {table} WHERE {col} IS NOT NULL AND {col} != ''"
                ).fetchall()
                for row_id, path_val in rows:
                    name = Path(str(path_val).replace("\\", "/")).name
                    if name and (theme.IMAGES_DIR / name).is_file():
                        portable = f"images/{name}"
                        if path_val != portable:
                            conn.execute(
                                f"UPDATE {table} SET {col} = ? WHERE id = ?",
                                (portable, row_id),
                            )
