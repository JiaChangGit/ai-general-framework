import io
import unittest
from boltons.jsonutils import JSONLIterator

class Iterate(unittest.TestCase):
    def test_all_lines(self):
        self.assertEqual(list(JSONLIterator(io.StringIO('{"1": 1}\n{"2": 2}\n'))), [{"1": 1}, {"2": 2}])
