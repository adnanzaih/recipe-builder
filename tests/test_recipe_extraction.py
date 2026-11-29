import json
import unittest
from unittest.mock import patch

from recipe_extraction import extract_recipe


class RecipeExtractionTests(unittest.TestCase):
    @patch("recipe_extraction.OpenAI")
    def test_extracts_multiple_images_into_combined_recipe_fields(
        self,
        openai_factory,
    ) -> None:
        payload = {
            "title": "Herb Bread",
            "ingredients": [
                {
                    "amount": "2",
                    "unit": "cups",
                    "name": "flour",
                    "notes": "sifted",
                },
                {
                    "amount": "1",
                    "unit": "cup",
                    "name": "milk",
                    "notes": "",
                },
            ],
            "directions": [
                "Combine the ingredients.",
                "Bake until golden.",
            ],
        }
        client = openai_factory.return_value
        client.chat.completions.create.return_value.choices[0].message.content = (
            json.dumps(payload)
        )

        recipe = extract_recipe(
            images=[b"first page", b"second page"],
            api_key="test-key",
            model="gpt-4o-mini",
        )

        self.assertEqual(recipe["title"], "Herb Bread")
        self.assertEqual(
            recipe["ingredients"],
            ["2 cups flour (sifted)", "1 cup milk"],
        )
        self.assertEqual(
            recipe["directions"],
            ["Combine the ingredients.", "Bake until golden."],
        )
        self.assertEqual(set(recipe), {"title", "ingredients", "directions"})
        request = client.chat.completions.create.call_args.kwargs
        schema = request["response_format"]["json_schema"]["schema"]
        self.assertEqual(
            set(schema["properties"]),
            {"title", "ingredients", "directions"},
        )
        self.assertIn("directions", schema["required"])
        self.assertEqual(request["model"], "gpt-4o-mini")
        user_content = request["messages"][1]["content"]
        self.assertEqual(len(user_content), 3)
        image_urls = [
            item["image_url"]["url"]
            for item in user_content
            if item["type"] == "image_url"
        ]
        self.assertEqual(len(image_urls), 2)
        self.assertTrue(
            all(url.startswith("data:image/jpeg;base64,") for url in image_urls)
        )

    @patch("recipe_extraction.OpenAI")
    def test_returns_empty_directions_when_images_have_no_visible_steps(
        self,
        openai_factory,
    ) -> None:
        client = openai_factory.return_value
        client.chat.completions.create.return_value.choices[0].message.content = (
            json.dumps(
                {
                    "title": "Fruit Salad",
                    "ingredients": [],
                    "directions": [],
                }
            )
        )

        recipe = extract_recipe(
            images=[b"recipe page"],
            api_key="test-key",
            model="gpt-4o-mini",
        )

        self.assertEqual(recipe["directions"], [])

    @patch("recipe_extraction.OpenAI")
    def test_requires_at_least_one_image(self, openai_factory) -> None:
        with self.assertRaisesRegex(ValueError, "at least one"):
            extract_recipe(images=[], api_key="test-key", model="gpt-4o-mini")

        openai_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
