import unittest
import humanize

class IntWord(unittest.TestCase):
    def test_values(self):
        self.assertEqual(humanize.intword(1000000), "1.0 million")
        self.assertEqual(humanize.intword(1200000000), "1.2 billion")
        self.assertEqual(humanize.intword(999999), "1.0 million")
