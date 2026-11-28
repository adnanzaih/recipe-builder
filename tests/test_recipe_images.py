from io import BytesIO
import unittest

from PIL import Image

from recipe_images import normalize_recipe_photo, recipe_thumbnail


class RecipeImageTests(unittest.TestCase):
    def test_normalizes_upload_and_creates_compact_thumbnail(self) -> None:
        source = BytesIO()
        Image.new("RGBA", (1200, 800), (200, 80, 40, 100)).save(source, format="PNG")

        normalized = normalize_recipe_photo(source.getvalue(), "image/png")
        thumbnail = recipe_thumbnail(normalized)

        with Image.open(BytesIO(normalized)) as stored:
            self.assertEqual(stored.format, "JPEG")
            self.assertLessEqual(max(stored.size), 1600)
        self.assertEqual(thumbnail.size, (640, 360))

    def test_rejects_mismatched_mime_type_and_invalid_image(self) -> None:
        source = BytesIO()
        Image.new("RGB", (4, 4), "red").save(source, format="PNG")

        with self.assertRaisesRegex(ValueError, "do not match"):
            normalize_recipe_photo(source.getvalue(), "image/jpeg")
        self.assertTrue(
            normalize_recipe_photo(
                source.getvalue(),
                "application/octet-stream",
            )
        )
        with self.assertRaisesRegex(ValueError, "valid JPEG"):
            normalize_recipe_photo(b"not an image", "image/jpeg")
        with self.assertRaisesRegex(ValueError, "JPEG, PNG, or WebP"):
            normalize_recipe_photo(b"image bytes", "image/svg+xml")


if __name__ == "__main__":
    unittest.main()
