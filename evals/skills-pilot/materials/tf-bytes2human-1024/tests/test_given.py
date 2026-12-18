import unittest
from boltons import strutils

class Bytes2Human(unittest.TestCase):
    def test_values(self):
        self.assertEqual(strutils.bytes2human(0), '0B')
        self.assertEqual(strutils.bytes2human(2048), '2K')
        self.assertEqual(strutils.bytes2human(1023), '1023B')
