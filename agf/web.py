"""Pages on the web: open one address, look a quote up on it, and let lychee follow the links of a finished site.

Only `film check --open-sources` and `page site` come here, and only for the addresses the caller names. Nothing is sent but the request."""

from __future__ import annotations

from glob import escape
import html
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import ipaddress
import json
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, unquote_to_bytes, urldefrag, urlsplit, urlunsplit
from urllib.request import HTTPHandler, HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from . import outside
from .common import AgfError, within
from .quotes import words

AGENT, MOST = "agf-check/1.0", 20_000_000
NOT_OPENED, ELSEWHERE, NOT_WEB = "an address inside this network is not opened", "it leads to another site:", "not a web address"


def _written(address: str) -> str:
    """One way of writing an address, so that two of them can be compared: letters outside ASCII, the host and the usual port."""
    split = urlsplit(address)
    host = unquote(split.hostname or "")
    try:
        host = host.encode("idna").decode()
    except UnicodeError:
        pass  # nobody answers there; the connection says so
    path = "%2F".join(quote(unquote_to_bytes(part), safe="/:@!$&'()*+,;=~-._") for part in re.split("%2f", split.path, flags=re.I))  # %2F is not a /
    port = "" if split.port in (None, {"http": 80, "https": 443}.get(split.scheme)) else f":{split.port}"
    return urlunsplit((split.scheme, (f"[{host}]" if ":" in host else host) + port, path,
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
    def checked(*where, **how):  # before TLS says hello
        reached = socket.create_connection(*where, **how)
        if not _global(reached.getpeername()[0]):
            reached.close()
            raise OSError(NOT_OPENED)
        return reached

    class Outer(kind):
        def __init__(self, *where, **how):
            super().__init__(*where, **how)
            self._create_connection = checked

        def connect(self):  # again, in case a later Python no longer asks _create_connection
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
        if urlsplit(address).scheme not in ("http", "https"):
            raise URLError(NOT_WEB)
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
            return NOT_WEB, "", b"", address
        plain = urldefrag(_written(address))[0]
    except ValueError:
        return NOT_WEB, "", b"", address
    if outer and inside(address):
        return NOT_OPENED, "", b"", address
    opener = build_opener(_Redirects(stay, outer), *((_Http, _Https) if outer else ()))
    for left in range(tries - 1, -1, -1):
        try:
            with opener.open(Request(plain, headers={"User-Agent": AGENT}), timeout=timeout) as answer:
                return answer.status, answer.headers.get("content-type", "").lower(), answer.read(MOST + 1), answer.geturl()
        except HTTPError as exc:
            exc.close()
            if exc.code not in (429, 503) or not left:
                return exc.code, "", b"", address
            time.sleep(2 * (tries - left))
        except (URLError, OSError, ValueError, HTTPException) as exc:
            why = str(getattr(exc, "reason", exc))[:200] or type(exc).__name__
            if not left or any(end in why for end in (NOT_OPENED, ELSEWHERE, NOT_WEB)):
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
        if len(body) > MOST:
            return None, f"longer than {MOST // 1_000_000} MB, not read"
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


def _uri(folder: Path) -> str:
    """The folder as lychee writes it, which leaves more characters alone than Path.as_uri does."""
    path = folder.as_posix()
    return "file://" + ("" if path.startswith("/") else "/") + quote(path, safe="/:!$&'()*+,;=@[]|~")


def _page(address: str) -> str:
    """One name for the ways to write the address of a page: /docs, /docs/, /docs/index.html and /docs/#part."""
    return re.sub(r"(?:/index)?(?:\.html?)?/?$", "", unquote(urlsplit(address).path))


def _site_map(base: str, most: int = 50) -> list[str]:
    """The pages that the site map of a live site names; a map may name further maps."""
    todo, seen, pages = [base + "/sitemap.xml"], set(), {}
    while todo and len(seen) < most:
        address = todo.pop()
        seen.add(address)
        text = fetch(address, stay=base)[2].decode("utf-8", "replace")
        for found in map(html.unescape, re.findall(r"<loc>\s*([^<]+?)\s*</loc>", text)):
            try:
                found = _written(found)
            except ValueError:
                continue
            if _belongs(found, base) and "<sitemapindex" in text:
                todo += [found] if found not in seen else []
            elif _belongs(found, base):
                pages[found] = None
    return list(pages)


def _lychee(words: list[str], pages: list[str]) -> dict:
    """Run it in an empty folder: it would take settings from a lychee.toml that lies where it starts."""
    with tempfile.TemporaryDirectory() as place:
        listing, empty = Path(place) / "pages.txt", Path(place) / "empty"
        listing.write_text("\n".join(pages), encoding="utf-8")
        empty.mkdir()
        command = [outside.program("lychee"), "-v", "--no-progress", "--format", "json", "--include-fragments", "--user-agent", AGENT, *words, "--files-from", str(listing)]
        try:
            done = subprocess.run(command, cwd=empty, env=outside.environment(), stdin=subprocess.DEVNULL, capture_output=True, timeout=3600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AgfError(f"lychee did not finish: {exc}") from exc
    try:
        if done.returncode not in (0, 2):  # 2: it found broken links
            raise ValueError
        return json.loads(done.stdout)
    except ValueError:
        raise AgfError(f"lychee stopped with {done.returncode}: {done.stderr.decode('utf-8', 'replace').strip()[-600:]}") from None


def _utf8(path: Path) -> bool:
    try:
        path.read_bytes().decode("utf-8")
        return True
    except (OSError, UnicodeError):
        return False


def site(args) -> dict:
    """The links of a finished site, followed by lychee. AGF only tells it where the site is and sorts what it says."""
    folder = Path(args.base).resolve() if not re.match(r"https?://", args.base) else None
    if folder and not (folder / "index.html").is_file():
        raise AgfError(f"{args.base} is neither a web address nor a folder with an index.html")
    if args.public and not re.match(r"https?://[^/]", args.public):
        raise AgfError("--public takes the address the site gets, for example https://example.org/docs")
    try:
        outside.program("lychee")
    except outside.Unavailable as exc:
        return outside.unavailable(exc)
    if folder:
        base, start = _uri(folder), folder.as_uri()
        pages = ["/" + path.relative_to(folder).as_posix() for path in sorted(folder.rglob("*")) if path.suffix.lower() in (".html", ".htm") and path.is_file()]
        # A link written with the address the site gets, or from its root, leads to the file in the folder; //host/x is a web address.
        words = ["--root-dir", str(folder), "--index-files", "index.html", "--fallback-extensions", "html", "--no-ignore", "--hidden"]
        if args.public:
            split = urlsplit(_written(args.public).rstrip("/"))
            words += ["--remap", rf"^(?:https?|file)://{re.escape(split.netloc + split.path)}(/|$|#|\?) {base.replace('$', '$$')}$1"]
            if split.path:
                words += ["--remap", rf"^{re.escape(base + split.path)}(/|$|#|\?) {base.replace('$', '$$')}$1"]
        words += ["--remap", r"^file://([^/]+)(/|$) https://$1$2", *(["--exclude-all-private"] if args.outside else ["--offline"])]
        unread = [page for page in pages if not _utf8(folder / page[1:])]  # lychee passes over them and says nothing (review 2026-12-26)
        report = _lychee(words, [escape(str(folder) + page) for page in pages])  # a folder called [x] would be a pattern to lychee
    else:
        base, unread = _written(args.base).rstrip("/"), []
        start = base
        mapped = _site_map(base)
        pages = list(dict.fromkeys([base + "/", *mapped]))
        only = ["--include", rf"^https?://{re.escape(base.partition('://')[2])}(/|$|#|\?)"]
        with tempfile.TemporaryDirectory() as place:
            listing = Path(place) / "sitemap.html"  # a page of the map that is missing is a broken link of the map
            listing.write_text("".join(f'<a href="{html.escape(page)}">.</a>' for page in pages), encoding="utf-8")
            report = _lychee(["--skip-missing", "--host-request-interval", "20ms", *([] if inside(base) or not args.outside else ["--exclude-all-private"]),
                              *([] if args.outside else only)], [*pages, escape(str(listing))])

    def shown(address: str) -> str:
        for root in (base, start, str(folder)):
            if address == root or address.startswith((root + "/", root + "\\", root + "#")):
                return unquote(address[len(root):]).replace("\\", "/") or "/"
        return "/sitemap.xml" if address.endswith("sitemap.html") and not folder else unquote(address)
    broken, missing, unsure, reached = set(), set(), set(), {""}
    for kind in ("error_map", "timeout_map"):
        for page, rows in report.get(kind, {}).items():
            for row in rows:
                answer, to, on = row["status"].get("text", kind), shown(row["url"]), shown(page)
                if "fragment" in answer.lower():
                    missing.add((to, on))
                    reached |= {_page(to)} if _page(to) != _page(on) else set()
                elif not _belongs(row["url"], base) and row["status"].get("code") in (401, 403, 405, 429, 503, 999):
                    unsure.add((to, str(row["status"]["code"]), on))  # many sites answer a program so and a person not
                else:
                    broken.add((to, "no such file" if answer.startswith("File not found") else answer.removeprefix("Rejected status code: "), on))
    for page, rows in report.get("success_map", {}).items():
        for row in rows:
            if folder and row["url"].startswith("file:") and not row["url"].startswith(base):
                broken.add((shown(row["url"]), "leads out of the folder", shown(page)))
            elif not page.endswith("sitemap.html") and _page(shown(row["url"])) != _page(shown(page)):
                reached.add(_page(shown(row["url"])))
    alone = [shown(page) for page in pages if _page(shown(page)) not in reached | {"/404"}]
    read = len(pages) - len(unread) - sum(on == "/sitemap.xml" for _, _, on in broken)
    problems = bool(broken or missing)
    rest = "" if folder or mapped else " Only the start page was read, because the site has no sitemap.xml: give the folder with the finished site instead."
    if unread:
        rest += f" {len(unread)} pages are not UTF-8, and their links were not read: {', '.join(unread[:args.show])}."
    links = report.get("total", 0) - (0 if folder else len(pages))  # without the ones in our own list of the pages of the map
    if links <= 0:
        rest = " No link was found at all, so nothing was checked."
    broken, missing, unsure = sorted(broken), sorted(missing), sorted(unsure)
    return {"status": "PROBLEMS" if problems else "INCOMPLETE" if rest else "CLEAN", "pages": read, "links": max(links, 0),
            "links_to_other_sites_not_opened": 0 if args.outside else sum(not _belongs(row["url"], base) and row["url"].startswith("http") for rows in report.get("excluded_map", {}).values() for row in rows),
            "broken": [{"to": to, "answer": answer, "on": page} for to, answer, page in broken[:args.show]], "anchors_missing": [{"to": to, "on": page} for to, page in missing[:args.show]],
            "nobody_links_to": alone[:args.show], **({"other_sites_that_refuse_programs": [{"to": to, "answer": answer, "on": page} for to, answer, page in unsure[:args.show]]} if unsure else {}),
            "checked_by": f"lychee {outside.version('lychee')}", "_exit_code": 1 if problems or rest else 0,
            "summary": f"{read} pages: {len(broken)} broken links, {len(missing)} missing anchors, {len(alone)} pages that no other page links to.{rest}",
            "meaning": "Links that a script writes are not seen. A link that works says nothing about what is on the page: look at some of them."}
