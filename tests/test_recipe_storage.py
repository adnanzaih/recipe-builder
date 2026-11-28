import sqlite3
import tempfile
import unittest
from pathlib import Path

from recipe_storage import (
    delete_recipe,
    get_recipe,
    initialize_database,
    list_recipes,
    save_recipe,
)


class RecipeStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "recipes.db"
        initialize_database(self.database)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_saves_lists_updates_and_deletes_recipe(self) -> None:
        recipe = {
            "title": "Tomato soup",
            "ingredients": ["2 cups tomatoes", "1 tsp salt"],
            "directions": ["Chop tomatoes.", "Simmer."],
            "notes": "Use ripe tomatoes.",
            "reference_link": "https://example.com/soup",
            "photo": b"local jpeg data",
        }

        recipe_id = save_recipe(recipe, path=self.database)
        stored = get_recipe(recipe_id, path=self.database)

        self.assertIsNotNone(stored)
        self.assertEqual(stored["ingredients"], recipe["ingredients"])
        self.assertEqual(stored["directions"], recipe["directions"])
        self.assertEqual(stored["reference_link"], recipe["reference_link"])
        self.assertEqual(stored["photo"], recipe["photo"])
        self.assertEqual(
            [item["title"] for item in list_recipes(self.database)],
            ["Tomato soup"],
        )

        recipe["title"] = "Roasted tomato soup"
        recipe["photo"] = None
        save_recipe(recipe, recipe_id=recipe_id, path=self.database)
        updated = get_recipe(recipe_id, self.database)
        self.assertEqual(updated["title"], "Roasted tomato soup")
        self.assertEqual(updated["photo"], b"local jpeg data")
        save_recipe(recipe, recipe_id=recipe_id, path=self.database, remove_photo=True)
        self.assertIsNone(get_recipe(recipe_id, self.database)["photo"])

        delete_recipe(recipe_id, path=self.database)
        self.assertEqual(list_recipes(self.database), [])

    def test_rejects_empty_recipe_title(self) -> None:
        with self.assertRaisesRegex(ValueError, "title is required"):
            save_recipe(
                {
                    "title": "  ",
                    "ingredients": [],
                    "directions": [],
                    "notes": "",
                    "reference_link": "",
                    "photo": None,
                },
                path=self.database,
            )

    def test_migrates_existing_database_without_losing_recipes(self) -> None:
        legacy_database = Path(self.temporary_directory.name) / "legacy.db"
        connection = sqlite3.connect(legacy_database)
        try:
            with connection:
                connection.execute(
                    """
                    CREATE TABLE recipes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL,
                        yield_text TEXT NOT NULL DEFAULT '',
                        prep_time TEXT NOT NULL DEFAULT '',
                        cook_time TEXT NOT NULL DEFAULT '',
                        ingredients_json TEXT NOT NULL,
                        directions_json TEXT NOT NULL,
                        notes TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO recipes (
                        title, ingredients_json, directions_json, notes
                    ) VALUES (?, ?, ?, ?)
                    """,
                    ("Old recipe", '["1 cup flour"]', '["Mix"]', "Family note"),
                )
        finally:
            connection.close()

        initialize_database(legacy_database)
        migrated = list_recipes(legacy_database)[0]

        self.assertEqual(migrated["title"], "Old recipe")
        self.assertEqual(migrated["ingredients"], ["1 cup flour"])
        self.assertEqual(migrated["directions"], ["Mix"])
        self.assertEqual(migrated["notes"], "Family note")
        self.assertEqual(migrated["reference_link"], "")
        self.assertIsNone(migrated["photo"])

    def test_rejects_non_http_reference_links(self) -> None:
        recipe = {
            "title": "Soup",
            "ingredients": [],
            "directions": [],
            "notes": "",
            "reference_link": "javascript:alert(1)",
            "photo": None,
        }

        with self.assertRaisesRegex(ValueError, "HTTP or HTTPS"):
            save_recipe(recipe, path=self.database)


if __name__ == "__main__":
    unittest.main()
