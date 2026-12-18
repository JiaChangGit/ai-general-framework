import unittest
from boltons.setutils import IndexedSet

class Slicing(unittest.TestCase):
    def test_fresh(self):
        x = IndexedSet(range(10))
        self.assertEqual(list(x[1:4]), [1, 2, 3])
        self.assertEqual(list(x[-3:]), [7, 8, 9])
        self.assertIsInstance(x[1:4], IndexedSet)
