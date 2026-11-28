import unittest

from recipe_rendering import escape_markdown


class RecipeRenderingTests(unittest.TestCase):
    def test_escapes_html_and_markdown_from_recipe_text(self) -> None:
        rendered = escape_markdown(
            '<script>alert("x")</script> [open](javascript:alert(1)) **bold**'
        )

        self.assertNotIn("<script>", rendered)
        self.assertNotIn("[open]", rendered)
        self.assertNotIn("**bold**", rendered)
        self.assertIn("&lt;script&gt;", rendered)


if __name__ == "__main__":
    unittest.main()
