import unittest
from datetime import datetime, timezone

# Target module under test
import helpers


class TestHelpers(unittest.TestCase):
    # validate_password_requirements -------------------------------------------------
    def test_validate_password_requirements_happy_path(self):
        """A password meeting all rules should be valid."""
        is_valid, message = helpers.validate_password_requirements("Abcdef1!")
        self.assertTrue(is_valid)
        self.assertEqual(message, "Password is valid")

    def test_validate_password_requirements_reports_all_missing(self):
        """Password lacking multiple categories should list each missing one.

        Here we provide only lowercase letters, so we expect the error to mention
        uppercase, special characters, and numbers.
        """
        is_valid, message = helpers.validate_password_requirements("onlylowercase")
        self.assertFalse(is_valid)
        self.assertIn("uppercase", message)
        self.assertIn("special", message)
        self.assertIn("number", message)

    def test_validate_password_requirements_empty(self):
        """Empty password should be rejected with a clear message."""
        is_valid, message = helpers.validate_password_requirements("")
        self.assertFalse(is_valid)
        self.assertEqual(message, "Password is required")

    # to_epoch_ms -------------------------------------------------------------------
    def test_to_epoch_ms_from_datetime(self):
        """Datetime with tzinfo should convert to milliseconds accurately."""
        dt = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(helpers.to_epoch_ms(dt), 1704067200000)

    def test_to_epoch_ms_from_seconds_int(self):
        """Second-based epoch integers should be scaled to ms."""
        self.assertEqual(helpers.to_epoch_ms(1704067200), 1704067200000)

    def test_to_epoch_ms_from_microseconds_int(self):
        """Microsecond-based epoch integers should be reduced to ms."""
        self.assertEqual(helpers.to_epoch_ms(1704067200000000), 1704067200000)

    def test_to_epoch_ms_invalid_value(self):
        """Non-convertible values should return None (graceful failure)."""
        self.assertIsNone(helpers.to_epoch_ms("not-a-number"))

    # get_user_from_data -------------------------------------------------------------
    def test_get_user_from_data_prefers_user_key(self):
        """Function should prefer the 'user' key over legacy 'username'."""
        self.assertEqual(helpers.get_user_from_data({"user": "Alice", "username": "Bob"}), "Alice")

    def test_get_user_from_data_falls_back_to_username(self):
        """If 'user' is missing, it should fall back to 'username'."""
        self.assertEqual(helpers.get_user_from_data({"username": "Carol"}), "Carol")

    def test_get_user_from_data_handles_weird_input(self):
        """Robustness: if values are not strings, still return something meaningful."""
        self.assertEqual(helpers.get_user_from_data({"user": 123}), "123")

    # pick_ice_breaker -------------------------------------------------------------
    def test_pick_ice_breaker_returns_string(self):
        prompt = helpers.pick_ice_breaker()
        self.assertIsInstance(prompt, str)
        self.assertTrue(len(prompt) > 0)


if __name__ == "__main__":
    # Allow running this file directly: `python tests/test_helpers.py`
    unittest.main()


