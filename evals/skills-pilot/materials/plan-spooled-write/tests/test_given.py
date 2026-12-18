import unittest
from boltons.ioutils import SpooledBytesIO

class Writing(unittest.TestCase):
    def test_write_then_read(self):
        s = SpooledBytesIO()
        s.write(b'abc')
        self.assertEqual(s.getvalue(), b'abc')
