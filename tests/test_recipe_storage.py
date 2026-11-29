import sqlite3
import tempfile
import unittest
from pathlib import Path

from recipe_auth import hash_password, verify_password
from recipe_storage import (
    clear_login_failures,
    create_initial_admin,
    create_user,
    delete_recipe,
    get_recipe,
    get_user_auth_record,
    initialize_database,
    list_recipes,
    list_users,
    record_failed_login,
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

    def test_user_credentials_are_stored_in_a_separate_table(self) -> None:
        owner_hash = hash_password("correct horse battery")
        owner_id = create_initial_admin("Owner", owner_hash, self.database)
        user_hash = hash_password("another strong passphrase")
        user_id = create_user("Family", user_hash, self.database)

        owner = get_user_auth_record("owner", self.database)
        family = get_user_auth_record("FAMILY", self.database)
        self.assertEqual(owner["id"], owner_id)
        self.assertTrue(owner["is_admin"])
        self.assertEqual(owner["password_hash"], owner_hash)
        self.assertEqual(family["id"], user_id)
        self.assertFalse(family["is_admin"])
        self.assertTrue(verify_password("another strong passphrase", family["password_hash"]))
        self.assertEqual(
            [user["username"] for user in list_users(self.database)],
            ["family", "owner"],
        )
        connection = sqlite3.connect(self.database)
        try:
            recipe_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(recipes)")
            }
            user_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
        finally:
            connection.close()
        self.assertNotIn("password_hash", recipe_columns)
        self.assertIn("password_hash", user_columns)

    def test_initial_owner_is_one_time_and_failed_logins_lock_account(self) -> None:
        password_hash = hash_password("correct horse battery")
        owner_id = create_initial_admin("owner", password_hash, self.database)
        with self.assertRaisesRegex(ValueError, "already been completed"):
            create_initial_admin("second", password_hash, self.database)

        for _ in range(5):
            record_failed_login(owner_id, self.database)
        account = get_user_auth_record("owner", self.database)
        self.assertGreater(account["locked_until"], 0)
        self.assertEqual(account["failed_login_attempts"], 0)

        clear_login_failures(owner_id, self.database)
        self.assertEqual(get_user_auth_record("owner", self.database)["locked_until"], 0)


if __name__ == "__main__":
    unittest.main()
