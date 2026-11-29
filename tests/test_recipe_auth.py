import unittest

from recipe_auth import hash_password, normalize_username, verify_password


class RecipeAuthTests(unittest.TestCase):
    def test_password_hashes_are_salted_and_verified(self) -> None:
        first_hash = hash_password("correct horse battery")
        second_hash = hash_password("correct horse battery")

        self.assertNotEqual(first_hash, second_hash)
        self.assertTrue(verify_password("correct horse battery", first_hash))
        self.assertFalse(verify_password("incorrect password", first_hash))
        self.assertFalse(verify_password("correct horse battery", None))

    def test_password_and_username_validation(self) -> None:
        self.assertEqual(normalize_username("  Family.Name  "), "family.name")
        with self.assertRaisesRegex(ValueError, "at least 12 characters"):
            hash_password("short")
        with self.assertRaisesRegex(ValueError, "Usernames must be"):
            normalize_username("x")
        self.assertFalse(verify_password("password", "malformed"))


if __name__ == "__main__":
    unittest.main()
