import pickle
import unittest
from boltons.dictutils import OrderedMultiDict as OMD

class Copying(unittest.TestCase):
    def test_pickle_keeps_values(self):
        omd = OMD([('a', 1), ('a', 2), ('b', 3)])
        self.assertEqual(pickle.loads(pickle.dumps(omd)).getlist('a'), [1, 2])
