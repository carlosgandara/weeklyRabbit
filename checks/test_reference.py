import unittest
from reference import REQUIRED, validate


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.review = "Reference revision `timer-tracker@" + "a"*40 + "`\nReviewed tree `abc`\n"
        self.review += "\n".join(
            f"| {name} | auth.py | auth.py | none | unchanged | compared source | tests/test_accounts.py |"
            for name in sorted(REQUIRED))

    def test_complete(self):
        self.assertEqual(validate(self.review, "abc", ""), [])

    def test_missing_stale_and_unapproved(self):
        for review in ("", self.review.replace("abc", "old"), self.review.replace("Profile", "Something"),
                       self.review.replace("unchanged", "open"), self.review.replace("none", "extra"),
                       self.review.replace("unchanged", "approved"), self.review.replace("auth.py", "absent.py")):
            with self.subTest(review=review):
                self.assertTrue(validate(review, "abc", ""))

    def test_manual_zone_even_if_marked_unchanged(self):
        self.assertTrue(validate(self.review, "abc", '<input name="zone">'))
