"""Pages on the web, or a finished site in a folder: open one address, look a quote up on it, follow every link of a site.

Only `film check --open-sources` and `page site` come here, and only for the addresses the caller names. Nothing is sent but the request."""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import html
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import ipaddress
import mimetypes
from pathlib import Path
import re
import socket
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, unquote_to_bytes, urldefrag, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPHandler, HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from .common import AgfError, within
from .quotes import words

AGENT, MOST = "agf-check/1.0", 20_000_000
NOT_OPENED, ELSEWHERE = "an address inside this network is not opened", "it leads to another site:"
HERE = "http://folder.invalid"  # the address that a site in a folder gets
LINKING = {"a", "area", "link", "img", "script", "source", "iframe", "video", "audio"}


def _written(address: str) -> str:
    """One way of writing an address, so that two of them can be compared: letters outside ASCII, the host and the usual port."""
    split = urlsplit(address)
    host = unquote(split.hostname or "")
    try:
        host = host.encode("idna").decode()
    except UnicodeError:
        pass  # nobody answers there; the connection says so
    port = "" if split.port in (None, {"http": 80, "https": 443}.get(split.scheme)) else f":{split.port}"
    return urlunsplit((split.scheme, (f"[{host}]" if ":" in host else host) + port, quote(unquote_to_bytes(split.path), safe="/:@!$&'()*+,;=~-._"),
                       quote(split.query, safe="/%:@!$&'()*+,;=~-._?"), split.fragment))


def _belongs(address: str, base: str) -> bool:
    """Whether an address is part of this site; http and https are the same site. Both as _written."""
    rest, start = address.partition("://")[2], base.partition("://")[2]
    return rest == start or rest.startswith((start + "/", start + "?", start + "#"))


def _global(address: str) -> bool:
    return ipaddress.ip_address(address.partition("%")[0]).is_global


def inside(address: str) -> bool:
    """Whether an address leads into this computer or its own network: a plan written by a model must not make AGF look there."""
    try:
        host = urlsplit(_written(address)).hostname
        return any(not _global(row[4][0]) for row in socket.getaddrinfo(host, None))
    except (OSError, ValueError):
        return False  # nobody answers there; fetch says so


def _outer(kind):
    """A connection that looks at whom it really reached before it sends anything: a host can be spelled in many ways, and a name can change its address.
    A request through a proxy does not use it, because the proxy may well be inside; then only the look at the address is left."""
    class Outer(kind):
        def connect(self):
            super().connect()
            if not _global(self.sock.getpeername()[0]):
                self.close()
                raise OSError(NOT_OPENED)
    return Outer


class _Http(HTTPHandler):
    def http_open(self, request):
        return self.do_open(HTTPConnection if request.has_proxy() else _outer(HTTPConnection), request)


class _Https(HTTPSHandler):
    def https_open(self, request):
        return self.do_open(HTTPSConnection if getattr(request, "_tunnel_host", None) else _outer(HTTPSConnection), request)


class _Redirects(HTTPRedirectHandler):
    def __init__(self, stay: str | None, outer: bool):
        self.stay, self.outer = stay, outer

    def redirect_request(self, request, answer, code, message, headers, address):
        if self.stay and not _belongs(_written(address), self.stay):
            raise URLError(f"{ELSEWHERE} {address}")
        if self.outer and inside(address):
            raise URLError(NOT_OPENED)
        return super().redirect_request(request, answer, code, message, headers, address)


def fetch(address: str, stay: str | None = None, outer: bool = False, tries: int = 3, timeout: float = 30) -> tuple[int | str, str, bytes, str]:
    """(status or what went wrong, content type, body, the address that answered). `stay`: do not follow a redirect out of this site.
    `outer`: only the public network."""
    try:
        split = urlsplit(address)
        if split.scheme not in ("http", "https") or not split.hostname:
            return "not a web address", "", b"", address
        plain = urldefrag(_written(address))[0]
    except ValueError:
        return "not a web address", "", b"", address
    if outer and inside(address):
        return NOT_OPENED, "", b"", address
    opener = build_opener(_Redirects(stay, outer), *((_Http, _Https) if outer else ()))
    for left in range(tries - 1, -1, -1):
        try:
            with opener.open(Request(plain, headers={"User-Agent": AGENT}), timeout=timeout) as answer:
                return answer.status, answer.headers.get("content-type", ""), answer.read(MOST), answer.geturl()
        except HTTPError as exc:
            exc.close()
            if exc.code not in (429, 503) or not left:
                return exc.code, "", b"", address
            time.sleep(2 * (tries - left))
        except (URLError, OSError, ValueError, HTTPException) as exc:
            why = str(getattr(exc, "reason", exc))[:200] or type(exc).__name__
            if not left or NOT_OPENED in why or ELSEWHERE in why:
                return why, "", b"", address
            time.sleep(1)
    return "no answer", "", b"", address


def text_at(source: str, folder: Path) -> tuple[str | None, str]:
    """(the words at an address or in a file of the folder, or None; why not)."""
    try:
        if not re.match(r"https?://", source, re.I):
            path = within(folder, folder / source)
            return (words(path), "") if path.is_file() else (None, "no such file")
        status, kind, body, _ = fetch(source, outer=True)
        if status != 200:
            return None, str(status)
        with tempfile.TemporaryDirectory() as place:
            path = Path(place) / ("page.pdf" if "pdf" in kind or body[:5] == b"%PDF-" else "page.html" if "html" in kind else "page.txt")
            named = re.search(rb"charset\s*=\s*[\"']?\s*([\w-]+)", kind.encode() + b" " + body[:3000], re.I)
            try:
                path.write_bytes(body if path.suffix == ".pdf" else body.decode(named[1].decode() if named else "utf-8", "replace").encode("utf-8"))
            except LookupError:
                return None, f"unknown character set {named[1].decode()}"
            return words(path), ""
    except AgfError as exc:
        return None, str(exc)[:120]


def _from_folder(folder: Path):
    """What a plain web server such as GitHub Pages would answer from this folder."""
    def get(address: str) -> tuple[int | str, str, bytes, str]:
        name = unquote(urlsplit(address).path).strip("/")
        index = folder / name / "index.html"
        for path in (folder / name, folder / f"{name}.html", index):
            if path.is_file() and path.resolve().is_relative_to(folder):
                return 200, mimetypes.guess_type(path.name)[0] or "", path.read_bytes(), address.rstrip("/") + "/" if path == index else address
        return 404, "", b"", address
    return get


class _Page(HTMLParser):
    """The links of a page and the places in it that a link can lead to."""

    def __init__(self, text: str):
        super().__init__()
        self.names, self.links, self.base = set(), [], ""
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attributes):
        for key, value in attributes:
            if value and (key == "id" or key == "name" and tag == "a"):
                self.names.add(value)
            elif value and key in ("href", "src") and tag in LINKING:
                self.links.append(value.strip())
            elif value and key == "href" and tag == "base":
                self.base = self.base or value.strip()


def site(args) -> dict:
    """Every page that can be reached from the start page and the site map; what they point to, and whether it is there."""
    folder = Path(args.base).resolve() if not re.match(r"https?://", args.base) else None
    if folder and not (folder / "index.html").is_file():
        raise AgfError(f"{args.base} is neither a web address nor a folder with an index.html")
    base, get = (HERE, _from_folder(folder)) if folder else (_written(args.base).rstrip("/"), lambda address: fetch(address, stay=base))
    public = _written(args.public or "").rstrip("/")  # links written with the public address belong to the site in the folder

    def own(address: str) -> str:
        address = _written(address)
        root = next((root for root in (public, base) if root and _belongs(address, root)), None)
        return base + address.partition("://")[2][len(root.partition("://")[2]):] if root else address

    status: dict[str, int | str] = {}
    answered: dict[str, str] = {}  # the address an answer came from, for the one that was asked for: /docs is sent on to /docs/
    anchors: dict[str, set[str]] = {}  # these two by the address that answered, so that a page counts once
    links: dict[str, set[tuple[str, str]]] = defaultdict(set)
    outside: set[str] = set()
    names = re.findall(r"<loc>\s*([^<]+?)\s*</loc>", get(base + "/sitemap.xml")[2].decode("utf-8", "replace"))
    todo = list(dict.fromkeys([base + "/", *(place for name in names if _belongs(place := own(html.unescape(name)), base))]))
    seen, cut = set(todo), False
    with ThreadPoolExecutor(1 if folder else 6) as pool:
        while todo:
            answers, todo = list(zip(todo, pool.map(get, todo))), []
            for address, (code, kind, body, final) in answers:
                if str(code).startswith(ELSEWHERE) and address != base + "/":
                    outside.add(str(code)[len(ELSEWHERE) + 1:])
                    code = 200
                status[address] = code
                if code != 200 or "html" not in kind:
                    continue
                here = answered[address] = own(final)
                page = _Page(body.decode("utf-8", "replace"))
                anchors[here] = page.names
                for raw in page.links:
                    if not raw or re.match(r"(?!https?:)[a-z][a-z0-9+.-]*:", raw, re.I):
                        continue
                    try:
                        target, part = urldefrag(own(urljoin(urljoin(here, page.base), raw)))
                    except ValueError:
                        target, part = f"{base}/{raw[:80]}", ""
                        status[target] = "not a web address"
                        seen.add(target)
                    if not _belongs(target, base):
                        outside.add(target)
                        continue
                    links[here].add((target, part))
                    if target not in seen:
                        if len(seen) >= args.most:
                            cut = True
                            continue
                        seen.add(target)
                        todo.append(target)

    def shown(address: str) -> str:
        return unquote(address[len(base):]) or "/"
    broken = sorted({(shown(target), str(status[target]), shown(page)) for page, rows in links.items() for target, _ in rows if status.get(target, 200) != 200})
    missing = sorted({(f"{shown(target)}#{part}", shown(page)) for page, rows in links.items() for target, part in rows
                      if part and part != "top" and answered.get(target) in anchors and not {part, unquote(part)} & anchors[answered[target]]})
    reached = {answered.get(target, target) for page, rows in links.items() for target, _ in rows if answered.get(target, target) != page}
    alone = sorted({shown(page) for page in anchors} - {shown(page) for page in reached} - {"/"})
    start = status[base + "/"]
    wrong = bool(broken or missing or start != 200)
    return {"status": "PROBLEMS" if wrong else "INCOMPLETE" if cut else "CLEAN", "pages": len(anchors), "files": len(status), "links_to_other_sites_not_opened": len(outside),
            "broken": [{"to": to, "answer": answer, "on": page} for to, answer, page in broken[:args.show]], "anchors_missing": [{"to": to, "on": page} for to, page in missing[:args.show]],
            "nobody_links_to": alone[:args.show], **({"stopped_at": args.most} if cut else {}), "_exit_code": 1 if wrong or cut else 0,
            "summary": f"{len(anchors)} pages: {len(broken)} broken links, {len(missing)} missing anchors, {len(alone)} pages that no other page links to." + ("" if start == 200 else f" The start page answered: {start}.") + (f" It stopped after {args.most} files, so the rest was not looked at (--most)." if cut else ""),
            "meaning": "Links that a script writes are not seen. A link that works says nothing about what is on the page: look at some of them."}
