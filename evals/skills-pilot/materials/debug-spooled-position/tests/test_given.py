import unittest
from boltons.ioutils import SpooledBytesIO, SpooledStringIO

class Spooled(unittest.TestCase):
    def test_bytes_round_trip(self):
        s = SpooledBytesIO()
        s.write(b'abc')
        s.seek(0)
        self.assertEqual(s.read(), b'abc')

    def test_text_len(self):
        s = SpooledStringIO()
        s.write('a☃bcd')
        self.assertEqual(s.len, 5)
