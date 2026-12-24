from argparse import Namespace
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest import mock

from agf import film, web
from agf.common import AgfError

PAGE = "<html><body><p>The leopard cat weighs <b>3 to 6</b>\nkilograms &amp; sleeps by day.</p></body></html>"


def served(test, answers: dict, kind: str = "text/html") -> int:
    """The port of a small server on this computer: bytes are a page, a string is an address to go on to."""
    class Pages(BaseHTTPRequestHandler):
        def do_GET(self):
            body = answers.get(self.path)
            self.send_response(302 if isinstance(body, str) else 200 if body else 404)
            self.send_header("Location", body) if isinstance(body, str) else self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body if isinstance(body, bytes) else b"")

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Pages)
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


class SourcesTest(unittest.TestCase):
    """2026-12-24: a page named from memory did not contain the statement; another page did."""

    def look(self, answer, **row):
        plan = {"facts": [{"say": "石虎 3～6 公斤", "source": "https://example.org/cat", "kind": "source", **row}]}
        with mock.patch.object(web, "fetch", return_value=(*answer, "https://example.org/cat")):
            return [item["rule"] for item in film._opened(plan, Path("."))]

    def test_the_words_have_to_stand_there(self):
        page = (200, "text/html", PAGE.encode())
        self.assertEqual(self.look(page, quote="weighs 3 to 6 kilograms & sleeps"), [])
        self.assertEqual(self.look(page, quote="weighs 5 kilograms"), ["quote-not-at-source"])
        self.assertEqual(self.look(page), ["source-without-quote"])
        self.assertEqual(self.look(page, quote="**"), ["source-without-quote"])
        self.assertEqual(self.look((404, "", b""), quote="x"), ["source-not-opened"])
        self.assertEqual(self.look(page, kind="invented"), [])

    def test_an_older_page_is_read_in_its_own_character_set(self):
        self.assertEqual(self.look((200, "text/html; charset=big5", "<p>石虎有三公斤</p>".encode("big5")), quote="石虎有三公斤"), [])
        self.assertEqual(self.look((200, "text/html", '<meta charset="big5"><p>石虎有三公斤</p>'.encode("big5")), quote="石虎有三公斤"), [])

    def test_a_file_of_the_project_and_no_other(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "inner").mkdir()
            (root / "note.txt").write_text("量到 24 格", encoding="utf-8")
            self.assertEqual(web.text_at("note.txt", root), ("量到 24 格", ""))
            self.assertIsNone(web.text_at("../note.txt", root / "inner")[0])

    def test_an_address_of_this_computer_is_not_opened(self):
        for address in ("http://127.0.0.1:4000/", "http://localhost/", "http://[::1]/", "http://169.254.169.254/latest", "http://127%2e0%2e0%2e1/", "http://%6cocalhost/"):
            self.assertEqual(web.text_at(address, Path(".")), (None, web.NOT_OPENED), address)
        self.assertIsNone(web.text_at("http://2130706433/", Path("."))[0])  # Linux reads this as 127.0.0.1, Windows as no name at all

    def test_the_connection_itself_is_looked_at(self):  # Sonnet review, 2026-12-25: %6cocalhost got past the look at the name
        port = served(self, {"/": b"secret"})
        with mock.patch.object(web, "inside", return_value=False), mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"}):
            self.assertEqual(web.fetch(f"http://127.0.0.1:{port}/", outer=True)[:3], (web.NOT_OPENED, "", b""))
        self.assertEqual(web.fetch(f"http://127.0.0.1:{port}/")[2], b"secret")

    def test_a_redirect_leads_neither_inside_nor_out_of_the_site(self):
        port = served(self, {"/a": "http://127.0.0.1:1/", "/b": "/c", "/c": b"here"})
        here = f"http://127.0.0.1:{port}"
        with mock.patch.object(web, "inside", side_effect=lambda address: address.endswith(":1/")), mock.patch.object(web, "_global", return_value=True):
            self.assertEqual(web.fetch(here + "/a", outer=True)[0], web.NOT_OPENED)
        self.assertEqual(web.fetch(here + "/a", stay=here)[0], f"{web.ELSEWHERE} http://127.0.0.1:1/")
        self.assertEqual(web.fetch(here + "/b", stay=here)[2:], (b"here", here + "/c"))

    def test_a_redirect_to_something_else_than_a_web_page_is_not_followed(self):  # Sonnet review, 2026-12-25: ftp has no look at whom it reached
        port = served(self, {"/a": "ftp://127.0.0.1:1/x"})
        for how in ({"stay": f"http://127.0.0.1:{port}"}, {}):
            self.assertEqual(web.fetch(f"http://127.0.0.1:{port}/a", **how)[0], web.NOT_WEB)

    def test_nothing_is_said_to_a_computer_inside_not_even_the_tls_hello(self):
        heard, door = [], socket.create_server(("127.0.0.1", 0))
        self.addCleanup(door.close)

        def listen():
            caller = door.accept()[0]
            caller.settimeout(5)
            heard.append(caller.recv(100))
            caller.close()
        listener = threading.Thread(target=listen, daemon=True)
        listener.start()
        with mock.patch.object(web, "inside", return_value=False), mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"}):
            self.assertEqual(web.fetch(f"https://127.0.0.1:{door.getsockname()[1]}/", outer=True, tries=1)[0], web.NOT_OPENED)
        listener.join(6)
        self.assertEqual(heard, [b""])

    def test_a_source_too_long_to_read_is_not_said_to_lack_the_words(self):
        with mock.patch.object(web, "MOST", 10), mock.patch.object(web, "fetch", return_value=(200, "text/html", b"x" * 11, "")):
            self.assertIn("not read", web.text_at("https://example.org/", Path("."))[1])

    def test_a_broken_address_or_server_is_an_answer(self):
        self.assertEqual(web.fetch("http://[x")[0], "not a web address")
        self.assertEqual(web.text_at("http://[x", Path(".")), (None, "not a web address"))
        with mock.patch.object(web, "build_opener") as opener:
            opener.return_value.open.side_effect = web.HTTPException("garbage")
            self.assertEqual(web.fetch("https://example.org/", tries=1)[0], "garbage")


class SiteTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def look(self, base=None, public=None, most=5000, **files):
        for name, text in files.items():
            path = self.root / (name.replace("__", "/") + ".html")
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return web.site(Namespace(base=base or str(self.root), public=public, most=most, show=40))

    def test_a_whole_site(self):
        result = self.look(index='<a href="a#two">x</a> <a href=\'https://me.example/sub/\'>y</a> <a href="https://other.example/">z</a> <a href="mailto:a@b.c">m</a>',
                           a='<h2 id="two">t</h2><script>x = "<a href=gone>";</script><!-- <a href="gone"> --><img src=" a "><a href="#top">up</a>', sub__index="<p id=x></p>", public="https://me.example")
        self.assertEqual((result["status"], result["pages"], result["links_to_other_sites_not_opened"], result["nobody_links_to"]), ("CLEAN", 3, 1, []))

    def test_what_is_broken_is_named_with_the_page_it_is_on(self):
        (self.root / "sitemap.xml").write_text("<loc>http://folder.invalid/lost</loc>", encoding="utf-8")
        result = self.look(index='<a href="a#gone">x</a><a href="nowhere">y</a>', a='<h2 id="two">t</h2>', lost="<p>")
        self.assertEqual(result["broken"], [{"to": "/nowhere", "answer": "404", "on": "/"}])
        (self.root / "sitemap.xml").write_text("<loc>http://folder.invalid/lost</loc><loc>https://a:abc/</loc><loc>http://folder.invalid/away</loc>", encoding="utf-8")
        self.assertEqual([(row["answer"], row["on"]) for row in self.look(index="<p>")["broken"]], [("404", "/sitemap.xml"), ("not a web address", "/sitemap.xml")])
        self.assertEqual((result["anchors_missing"], result["nobody_links_to"], result["_exit_code"]), ([{"to": "/a#gone", "on": "/"}], ["/lost"], 1))

    def test_a_folder_without_a_site_is_refused_and_a_limit_is_told(self):
        with self.assertRaisesRegex(AgfError, "index.html"):
            self.look()
        result = self.look(index='<a href="a">x</a><a href="nowhere">y</a>', a="", most=2)
        self.assertEqual((result["status"], result["stopped_at"], result["_exit_code"]), ("INCOMPLETE", 2, 1))

    def test_links_count_from_the_address_that_answered(self):  # a server sends /docs on to /docs/
        result = self.look(index='<a href="docs">x</a><a href="docs/">x</a>', docs__index='<a href="page">y</a>', docs__page="<p>")
        self.assertEqual((result["status"], result["nobody_links_to"], result["pages"]), ("CLEAN", [], 3))
        self.assertEqual(self.look(index='<a href="docs">x</a>', docs__index='<a href="other">y</a>', other="<p>")["broken"], [{"to": "/docs/other", "answer": "404", "on": "/docs/"}])

    def test_one_place_written_in_several_ways_is_one_place(self):  # Sonnet's second look, 2026-12-25: a site with Chinese in its address came out clean, unread
        self.assertEqual(web._written("HTTP://Example.org:80/圖/%e5%9c%96?a=%20#b"), "http://example.org/%E5%9C%96/%E5%9C%96?a=%20#b")
        self.assertTrue(web._belongs("https://example.org/a", "http://example.org"))
        self.assertFalse(web._belongs("https://example.org.evil/a", "https://example.org"))
        port = served(self, {"/%E5%9C%96/": '<a href="有">1</a><a href="沒有">2</a><a href="轉">3</a>'.encode(), "/%E5%9C%96/%E6%9C%89": b"<p>", "/%E5%9C%96/%E8%BD%89": "/%E5%9C%96/%E6%9C%89"})
        for name in ("圖", "%E5%9C%96"):
            result = self.look(base=f"http://127.0.0.1:{port}/{name}")
            self.assertEqual((result["pages"], result["broken"], result["links_to_other_sites_not_opened"]), (2, [{"to": "/沒有", "answer": "404", "on": "/"}], 0))

    def test_only_real_anchors_count_and_a_malformed_link_is_named(self):
        result = self.look(index='<a href="a#x">1</a><a href="a#y">2</a><a href="a#z">3</a><a href="a#w">4</a><a href="http://[x">5</a><a href="a#v">6</a>', a='<p data-id="x">id="w"</p><meta name="y"><a name="z"></a><p title="a > b" id="v">')
        self.assertEqual([row["to"] for row in result["anchors_missing"]], ["/a#w", "/a#x", "/a#y"])
        self.assertEqual(result["broken"], [{"to": "/http://[x", "answer": "not a web address", "on": "/"}])

    def test_a_slash_written_as_2f_is_not_a_folder(self):
        self.assertEqual(web._written("https://example.org/AC%2fDC/%7Ex"), "https://example.org/AC%2FDC/~x")
        self.assertEqual(self.look(index='<a href="a%2Fb">x</a>', a__b="<p>")["broken"], [{"to": "/a/b", "answer": "404", "on": "/"}])

    def test_a_site_that_was_not_read_is_not_clean(self):  # Sonnet review, 2026-12-25
        for kind, status in (("TEXT/HTML", "PROBLEMS"), ("", "PROBLEMS"), ("application/octet-stream", "INCOMPLETE")):
            port = served(self, {"/": b'<!DOCTYPE html><a href="/no">x</a>'}, kind)
            self.assertEqual(self.look(base=f"http://127.0.0.1:{port}")["status"], status, kind)
        port = served(self, {"/": b"<p>" + b" " * 20})
        with mock.patch.object(web, "MOST", 10):
            self.assertEqual(self.look(base=f"http://127.0.0.1:{port}")["status"], "INCOMPLETE")

    def test_over_http(self):
        port = served(self, {"/": b'<a href="/ok">x</a><a href="/no">y</a><a href="/away">z</a>', "/ok": b"<p>", "/away": "https://other.example/"})
        result = self.look(base=f"http://127.0.0.1:{port}")
        self.assertEqual((result["pages"], [row["to"] for row in result["broken"]], result["links_to_other_sites_not_opened"]), (2, ["/no"], 1))


if __name__ == "__main__":
    unittest.main()
