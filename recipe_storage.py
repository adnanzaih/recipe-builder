import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, TypedDict
from urllib.parse import urlsplit

from recipe_auth import normalize_username


class Recipe(TypedDict):
    title: str
    ingredients: list[str]
    directions: list[str]
    notes: str
    reference_link: str
    photo: bytes | None


class User(TypedDict):
    id: int
    username: str
    is_admin: bool


class UserAuthRecord(User):
    password_hash: str
    failed_login_attempts: int
    locked_until: float


DEFAULT_DATABASE_PATH = Path(__file__).parent / "data" / "recipes.db"


def database_path() -> Path:
    return Path(os.environ.get("RECIPE_DB_PATH", str(DEFAULT_DATABASE_PATH))).expanduser()


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def _database(path: Path) -> Iterator[sqlite3.Connection]:
    connection = _connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database(path: Path | None = None) -> None:
    with _database(path or database_path()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                ingredients_json TEXT NOT NULL,
                directions_json TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                reference_link TEXT NOT NULL DEFAULT '',
                photo BLOB,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
                failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        user_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(users)").fetchall()
        }
        if "failed_login_attempts" not in user_columns:
            connection.execute(
                "ALTER TABLE users ADD COLUMN failed_login_attempts "
                "INTEGER NOT NULL DEFAULT 0"
            )
        if "locked_until" not in user_columns:
            connection.execute(
                "ALTER TABLE users ADD COLUMN locked_until REAL NOT NULL DEFAULT 0"
            )
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(recipes)").fetchall()
        }
        if "reference_link" not in columns:
            connection.execute(
                "ALTER TABLE recipes ADD COLUMN reference_link TEXT NOT NULL DEFAULT ''"
            )
        if "photo" not in columns:
            connection.execute("ALTER TABLE recipes ADD COLUMN photo BLOB")


def user_count(path: Path | None = None) -> int:
    with _database(path or database_path()) as connection:
        row = connection.execute("SELECT COUNT(*) AS count FROM users").fetchone()
    return int(row["count"])


def create_initial_admin(
    username: str,
    password_hash: str,
    path: Path | None = None,
) -> int:
    normalized_username = normalize_username(username)
    with _database(path or database_path()) as connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise ValueError("Initial account setup has already been completed.")
        cursor = connection.execute(
            """
            INSERT INTO users (username, password_hash, is_admin)
            VALUES (?, ?, 1)
            """,
            (normalized_username, password_hash),
        )
        return int(cursor.lastrowid)


def create_user(
    username: str,
    password_hash: str,
    path: Path | None = None,
) -> int:
    normalized_username = normalize_username(username)
    try:
        with _database(path or database_path()) as connection:
            cursor = connection.execute(
                """
                INSERT INTO users (username, password_hash)
                VALUES (?, ?)
                """,
                (normalized_username, password_hash),
            )
            return int(cursor.lastrowid)
    except sqlite3.IntegrityError as error:
        raise ValueError("That username is already in use.") from error


def get_user_auth_record(
    username: str,
    path: Path | None = None,
) -> UserAuthRecord | None:
    try:
        normalized_username = normalize_username(username)
    except ValueError:
        return None

    with _database(path or database_path()) as connection:
        row = connection.execute(
            """
            SELECT id, username, is_admin, password_hash,
                   failed_login_attempts, locked_until
            FROM users
            WHERE username = ?
            """,
            (normalized_username,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "username": str(row["username"]),
        "is_admin": bool(row["is_admin"]),
        "password_hash": str(row["password_hash"]),
        "failed_login_attempts": int(row["failed_login_attempts"]),
        "locked_until": float(row["locked_until"]),
    }


def record_failed_login(user_id: int, path: Path | None = None) -> None:
    with _database(path or database_path()) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT failed_login_attempts, locked_until FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if row is None or float(row["locked_until"]) > time.time():
            return

        failures = int(row["failed_login_attempts"]) + 1
        if failures >= 5:
            connection.execute(
                """
                UPDATE users
                SET failed_login_attempts = 0, locked_until = ?
                WHERE id = ?
                """,
                (time.time() + 15 * 60, user_id),
            )
        else:
            connection.execute(
                "UPDATE users SET failed_login_attempts = ? WHERE id = ?",
                (failures, user_id),
            )


def clear_login_failures(user_id: int, path: Path | None = None) -> None:
    with _database(path or database_path()) as connection:
        connection.execute(
            """
            UPDATE users
            SET failed_login_attempts = 0, locked_until = 0
            WHERE id = ?
            """,
            (user_id,),
        )


def get_user(user_id: int, path: Path | None = None) -> User | None:
    with _database(path or database_path()) as connection:
        row = connection.execute(
            "SELECT id, username, is_admin FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "username": str(row["username"]),
        "is_admin": bool(row["is_admin"]),
    }


def list_users(path: Path | None = None) -> list[User]:
    with _database(path or database_path()) as connection:
        rows = connection.execute(
            "SELECT id, username, is_admin FROM users ORDER BY username COLLATE NOCASE"
        ).fetchall()
    return [
        {
            "id": int(row["id"]),
            "username": str(row["username"]),
            "is_admin": bool(row["is_admin"]),
        }
        for row in rows
    ]


def list_recipes(path: Path | None = None) -> list[dict[str, object]]:
    with _database(path or database_path()) as connection:
        rows = connection.execute(
            """
            SELECT id, title, ingredients_json, directions_json, notes,
                   reference_link, photo
            FROM recipes
            ORDER BY title COLLATE NOCASE, id
            """
        ).fetchall()
    return [_row_to_recipe(row) for row in rows]


def get_recipe(recipe_id: int, path: Path | None = None) -> dict[str, object] | None:
    with _database(path or database_path()) as connection:
        row = connection.execute(
            """
            SELECT id, title, ingredients_json, directions_json, notes,
                   reference_link, photo
            FROM recipes WHERE id = ?
            """,
            (recipe_id,),
        ).fetchone()
    return _row_to_recipe(row) if row else None


def save_recipe(
    recipe: Recipe,
    recipe_id: int | None = None,
    path: Path | None = None,
    remove_photo: bool = False,
) -> int:
    title = recipe["title"].strip()
    if not title:
        raise ValueError("A recipe title is required.")

    reference_link = recipe["reference_link"].strip()
    if reference_link and not _is_http_url(reference_link):
        raise ValueError("Reference links must be absolute HTTP or HTTPS URLs.")

    values = (
        title,
        json.dumps(recipe["ingredients"], ensure_ascii=False),
        json.dumps(recipe["directions"], ensure_ascii=False),
        recipe["notes"].strip(),
        reference_link,
    )
    with _database(path or database_path()) as connection:
        if recipe_id is None:
            cursor = connection.execute(
                """
                INSERT INTO recipes (
                    title, ingredients_json, directions_json, notes,
                    reference_link, photo
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (*values, recipe["photo"]),
            )
            return int(cursor.lastrowid)

        photo = recipe["photo"]
        if photo is None and not remove_photo:
            cursor = connection.execute(
                """
                UPDATE recipes
                SET title = ?, ingredients_json = ?, directions_json = ?,
                    notes = ?, reference_link = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (*values, recipe_id),
            )
        else:
            cursor = connection.execute(
                """
                UPDATE recipes
                SET title = ?, ingredients_json = ?, directions_json = ?,
                    notes = ?, reference_link = ?, photo = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (*values, None if remove_photo else photo, recipe_id),
            )
        if cursor.rowcount == 0:
            raise ValueError("That recipe no longer exists.")
        return recipe_id


def delete_recipe(recipe_id: int, path: Path | None = None) -> None:
    with _database(path or database_path()) as connection:
        cursor = connection.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
        if cursor.rowcount == 0:
            raise ValueError("That recipe no longer exists.")


def _row_to_recipe(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": json.loads(row["ingredients_json"]),
        "directions": json.loads(row["directions_json"]),
        "notes": row["notes"],
        "reference_link": row["reference_link"],
        "photo": row["photo"],
    }


def _is_http_url(value: str) -> bool:
    if any(ord(character) < 32 for character in value):
        return False
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme.lower() in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
    except ValueError:
        return False
