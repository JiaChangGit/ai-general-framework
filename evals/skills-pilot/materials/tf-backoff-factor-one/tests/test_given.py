import unittest
from boltons.iterutils import backoff

class Backoff(unittest.TestCase):
    def test_growth(self):
        self.assertEqual(backoff(1, 10), [1.0, 2.0, 4.0, 8.0, 10.0])
        self.assertEqual(backoff(1, 10, count=3), [1.0, 2.0, 4.0])
