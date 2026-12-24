import tempfile
import unittest
from pathlib import Path

from platform.bot.registration import RegistrationError, RegistrationStore, mask_phone, normalize_phone


class PhoneValidationTest(unittest.TestCase):
    def test_normalizes_international_numbers(self):
        self.assertEqual(normalize_phone("+20 123 456 7890"), "+201234567890")
        self.assertEqual(normalize_phone("00201234567890"), "+201234567890")
        self.assertEqual(normalize_phone("201234567890"), "+201234567890")
        self.assertEqual(normalize_phone("+1 (555) 123-4567"), "+15551234567")

    def test_rejects_invalid_numbers(self):
        for value in ("", "0123456789", "+0123456789", "+12", "+12345abc", "+123456"):
            with self.assertRaises(RegistrationError):
                normalize_phone(value)

    def test_masks_phone_for_display(self):
        masked = mask_phone("+201234567890")
        self.assertTrue(masked.startswith("+20"))
        self.assertTrue(masked.endswith("90"))
        self.assertNotIn("1234567", masked)


class RegistrationStoreTest(unittest.TestCase):
    def test_register_get_update_and_delete_persistently(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "users.db"
            store = RegistrationStore(path)
            record = store.register(10, 10, "+201234567890")
            self.assertEqual(record["phone"], "+201234567890")
            self.assertEqual(record["verified"], 1)
            self.assertEqual(record["status"], "active")
            self.assertTrue(store.is_registered(10))
            self.assertEqual(store.chat_ids(), [10])

            reopened = RegistrationStore(path)
            self.assertEqual(reopened.get(10)["phone"], "+201234567890")
            updated = reopened.update_phone(10, "+201234567891")
            self.assertEqual(updated["phone"], "+201234567891")
            self.assertTrue(reopened.delete(10))
            self.assertFalse(reopened.is_registered(10))
            self.assertIsNone(reopened.get(10))

    def test_blocks_duplicate_user_phone_and_unknown_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = RegistrationStore(Path(tmp) / "users.db")
            store.register(1, 1, "+201234567890")
            with self.assertRaises(RegistrationError) as duplicate_user:
                store.register(1, 1, "+201234567891")
            self.assertEqual(duplicate_user.exception.code, "already_registered")
            with self.assertRaises(RegistrationError) as duplicate_phone:
                store.register(2, 2, "+201234567890")
            self.assertEqual(duplicate_phone.exception.code, "phone_in_use")
            with self.assertRaises(RegistrationError) as unknown:
                store.update_phone(99, "+201234567892")
            self.assertEqual(unknown.exception.code, "not_registered")


if __name__ == "__main__":
    unittest.main()
