import unittest
from boltons.tableutils import Table

class ToText(unittest.TestCase):
    def test_simple(self):
        t = Table([['a', 'b'], [1, 2]])
        lines = t.to_text().splitlines()
        self.assertEqual(len(lines), 3)
