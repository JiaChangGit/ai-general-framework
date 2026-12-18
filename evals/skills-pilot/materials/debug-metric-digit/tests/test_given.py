import unittest
import humanize

class Metric(unittest.TestCase):
    def test_values(self):
        self.assertEqual(humanize.metric(1000, "", 0), "1 k")
        self.assertEqual(humanize.metric(100, "", 1), "100")
        self.assertEqual(humanize.metric(10.5123, "", 3), "10.5")
