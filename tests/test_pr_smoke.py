import unittest
from checks.availability import outage_status


class ReviewSmoke(unittest.TestCase):
    def test_after_48_hours(self):
        self.assertEqual(outage_status(1, 3 * 86400), "unconfirmed")
