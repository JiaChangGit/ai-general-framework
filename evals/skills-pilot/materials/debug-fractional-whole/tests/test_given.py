import unittest
import humanize

class Fractional(unittest.TestCase):
    def test_values(self):
        self.assertEqual(humanize.fractional(-1.3), "-1 3/10")
        self.assertEqual(humanize.fractional(-0.5), "-1/2")
        self.assertEqual(humanize.fractional(0.3), "3/10")
