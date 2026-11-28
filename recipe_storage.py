import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, TypedDict
from urllib.parse import urlsplit


class Recipe(TypedDict):
    title: str
    ingredients: list[str]
    directions: list[str]
    notes: str
    reference_link: str
    photo: bytes | None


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
