import json
import unittest
from unittest.mock import patch

from recipe_extraction import extract_recipe


class RecipeExtractionTests(unittest.TestCase):
    @patch("recipe_extraction.OpenAI")
    def test_extracts_image_into_editable_recipe_fields(self, openai_factory) -> None:
        payload = {
            "title": "Herb Bread",
            "ingredients": [
                {
                    "amount": "2",
                    "unit": "cups",
                    "name": "flour",
                    "notes": "sifted",
                }
            ],
        }
        client = openai_factory.return_value
        client.chat.completions.create.return_value.choices[0].message.content = json.dumps(payload)

        recipe = extract_recipe(
            image=b"sample image",
            mime_type="image/jpeg",
            api_key="test-key",
            model="gpt-4o-mini",
        )

        self.assertEqual(recipe["title"], "Herb Bread")
        self.assertEqual(recipe["ingredients"], ["2 cups flour (sifted)"])
        self.assertEqual(set(recipe), {"title", "ingredients"})
        request = client.chat.completions.create.call_args.kwargs
        schema = request["response_format"]["json_schema"]["schema"]
        self.assertEqual(set(schema["properties"]), {"title", "ingredients"})
        self.assertEqual(request["model"], "gpt-4o-mini")
        image_url = request["messages"][1]["content"][1]["image_url"]["url"]
        self.assertTrue(image_url.startswith("data:image/jpeg;base64,"))


if __name__ == "__main__":
    unittest.main()
