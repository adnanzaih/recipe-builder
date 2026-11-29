from io import BytesIO
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest

from recipe_auth import hash_password
from recipe_storage import (
    create_initial_admin,
    get_user_auth_record,
    initialize_database,
    list_recipes,
)


TEST_PASSWORD = "correct horse battery"


def _recipe_app(app_path: Path, database: Path) -> AppTest:
    initialize_database(database)
    return AppTest.from_file(str(app_path)).run()


class RecipeAppTests(unittest.TestCase):
    def test_photo_picker_accepts_multiple_recipe_pages(self) -> None:
        app_path = Path(__file__).parents[1] / "app.py"
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "recipes.db"
            with patch.dict(os.environ, {"RECIPE_DB_PATH": str(database)}):
                app = _recipe_app(app_path, database)
                app.segmented_control(key="main_view").set_value("Add a recipe").run()
                app.segmented_control(key="add_recipe_mode").set_value(
                    "Choose photos"
                ).run()
                photo = BytesIO()
                Image.new("RGB", (40, 30), "red").save(photo, format="PNG")
                app.file_uploader[0].upload("page1.png", photo.getvalue())
                app.file_uploader[0].upload("page2.png", photo.getvalue())
                app.run()

                self.assertEqual(len(app.exception), 0)
                self.assertEqual(len(app.file_uploader[0].value), 2)
                self.assertTrue(
                    any("2 photos selected" in item.value for item in app.caption)
                )
                self.assertFalse(app.button[0].disabled)

    @patch("recipe_extraction.extract_recipe")
    def test_extracted_directions_are_prefilled_for_review(
        self,
        extract_recipe_mock,
    ) -> None:
        app_path = Path(__file__).parents[1] / "app.py"
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "recipes.db"
            environment = {
                "RECIPE_DB_PATH": str(database),
                "OPENAI_API_KEY": "test-key",
            }
            with patch.dict(os.environ, environment):
                app = _recipe_app(app_path, database)
                app.segmented_control(key="main_view").set_value("Add a recipe").run()
                app.segmented_control(key="add_recipe_mode").set_value(
                    "Choose photos"
                ).run()
                photo = BytesIO()
                Image.new("RGB", (40, 30), "red").save(photo, format="PNG")
                app.file_uploader[0].upload("page.png", photo.getvalue()).run()
                extract_recipe_mock.return_value = {
                    "title": "Herb Bread",
                    "ingredients": ["2 cups flour"],
                    "directions": ["Mix the ingredients.", "Bake until golden."],
                }

                app.button[0].click().run()

                directions = next(
                    widget
                    for widget in app.text_area
                    if widget.label.startswith("Directions (optional)")
                )
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(
                    directions.value,
                    "Mix the ingredients.\nBake until golden.",
                )
                extract_recipe_mock.assert_called_once()

    def test_manual_recipe_appears_as_a_compact_collection_card(self) -> None:
        app_path = Path(__file__).parents[1] / "app.py"
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "recipes.db"
            with patch.dict(os.environ, {"RECIPE_DB_PATH": str(database)}):
                app = _recipe_app(app_path, database)
                app.segmented_control(key="main_view").set_value("Add a recipe").run()
                app.segmented_control(key="add_recipe_mode").set_value(
                    "Enter manually"
                ).run()
                app.segmented_control(key="photo_source_manual_0").set_value(
                    "Choose from library"
                ).run()
                cover = BytesIO()
                Image.new("RGB", (40, 30), "red").save(cover, format="PNG")
                app.file_uploader[0].upload("cover.png", cover.getvalue()).run()
                app.text_input[0].set_value("Tomato soup")
                app.text_input[1].set_value("https://example.com/soup")
                app.text_area[0].set_value("2 cups tomatoes\n1 tsp salt")
                app.text_area[1].set_value("Simmer gently")
                app.text_area[2].set_value("Use ripe tomatoes")
                app.form_submit_button[0].click().run()
                saved_recipe = list_recipes(database)[0]
                app.get_by_key("view_1").click().run()

                self.assertEqual(len(app.exception), 0)
                self.assertTrue(saved_recipe["photo"].startswith(b"\xff\xd8"))
                self.assertIn(
                    "Tomato soup",
                    [item.value for item in app.subheader],
                )
                self.assertIn("- 2 cups tomatoes", [item.value for item in app.markdown])
                self.assertIn("1. Simmer gently", [item.value for item in app.markdown])
                self.assertIn("Use ripe tomatoes", [item.value for item in app.markdown])
                self.assertEqual(
                    [item.url for item in app.link_button],
                    ["https://example.com/soup"],
                )
                self.assertIn(
                    "Choose Messages in the iPhone share sheet.",
                    [item.value for item in app.caption],
                )
                app.get_by_key("close_recipe_1").click().run()
                self.assertEqual(len(app.exception), 0)
                self.assertNotIn(
                    "Tomato soup",
                    [item.value for item in app.subheader],
                )
                self.assertIsNotNone(app.get_by_key("view_1"))

    def test_settings_are_available_without_sign_in(self) -> None:
        app_path = Path(__file__).parents[1] / "app.py"
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "recipes.db"
            with patch.dict(os.environ, {"RECIPE_DB_PATH": str(database)}):
                app = _recipe_app(app_path, database)
                app.segmented_control(key="main_view").set_value("Settings").run()
                self.assertEqual(len(app.exception), 0)
                self.assertIn("Settings", [item.value for item in app.header])
                self.assertNotIn(
                    "New username",
                    [item.label for item in app.text_input],
                )

    def test_app_opens_without_account_or_setup_token(self) -> None:
        app_path = Path(__file__).parents[1] / "app.py"
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "recipes.db"
            with patch.dict(os.environ, {"RECIPE_DB_PATH": str(database)}):
                app = AppTest.from_file(str(app_path)).run()
                self.assertEqual(len(app.exception), 0)
                self.assertIn("Recipe Binder", [item.value for item in app.title])
                self.assertFalse(
                    any(
                        "Authentication is disabled" in item.value
                        for item in app.warning
                    )
                )

    def test_existing_account_does_not_gate_app(self) -> None:
        app_path = Path(__file__).parents[1] / "app.py"
        with tempfile.TemporaryDirectory() as temporary_directory:
            database = Path(temporary_directory) / "recipes.db"
            with patch.dict(os.environ, {"RECIPE_DB_PATH": str(database)}):
                initialize_database(database)
                create_initial_admin("owner", hash_password(TEST_PASSWORD), database)
                app = _recipe_app(app_path, database)

                self.assertEqual(len(app.exception), 0)
                self.assertIn("Recipe Binder", [item.value for item in app.title])
                self.assertIsNotNone(get_user_auth_record("owner", database))


if __name__ == "__main__":
    unittest.main()
