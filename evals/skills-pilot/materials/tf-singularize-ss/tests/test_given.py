import unittest
from boltons import strutils

class Singularize(unittest.TestCase):
    def test_plurals(self):
        self.assertEqual(strutils.singularize('dogs'), 'dog')
        self.assertEqual(strutils.singularize('Glasses'), 'Glass')
        self.assertEqual(strutils.singularize('BUSES'), 'BUS')
