"""Read-only checks against the local web service. Standard library only."""
import gzip
import json
import re
import socket
import sys
from urllib.parse import urljoin, urlsplit, urlencode
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5186/"
assert urlsplit(base).hostname in ("localhost", "127.0.0.1")
# Docker publishes only on IPv4. Keep localhost in the Host header.
resolve = socket.getaddrinfo
def local_resolver(host, port, *args, **kwargs):
    return resolve("127.0.0.1" if host == "localhost" else host, port, *args, **kwargs)
socket.getaddrinfo = local_resolver
seen = set()
sizes = {}

def get(path, count=False):
    url = urljoin(base, path)
    assert urlsplit(url).netloc == urlsplit(base).netloc
    req = Request(url, headers={"Accept-Encoding": "gzip"})
    with urlopen(req, timeout=15) as res:
        body = res.read()
        enc = res.headers.get("Content-Encoding", "")
        if count:
            sizes[path] = len(body)
            print(path, len(body), enc or "identity")
        return (gzip.decompress(body) if enc == "gzip" else body).decode()

def css(path):
    if path in seen:
        return
    seen.add(path)
    sheet = get(path, True)
    for item in re.findall(r"""@import\s+(?:url\()?['"]([^'"]+)""", sheet):
        css(urljoin(path, item))

html = get("/", True)
assert "<article" in html and all(k not in html.lower() for k in ("<script", "mudblazor", ".wasm"))
for href in re.findall(r'<link rel="stylesheet" href="([^"]+)"', html):
    css(href)
assert len(seen) >= 2
logo = re.search(r'<link rel="icon" href="([^"]+)"',html)
assert logo and "<svg" in get(logo[1], True)
print("HTML + CSS + logo (bytes)", sum(sizes.values()))
assert sum(sizes.values()) < 32000
# Measure image files separately. Include every sample thumbnail, even lazy ones.
files = set(re.findall(r'<img [^>]*src="([^"]*studios/[^"]+\.webp)"',html))
assert any("bench-" in f for f in files)
photo_bytes = 0
for f in files:
    url = urljoin(base,f)
    assert urlsplit(url).netloc == urlsplit(base).netloc
    with urlopen(url,timeout=8) as res:
        content = res.read()
        assert content[:4] == b"RIFF" and content[8:12] == b"WEBP"
        photo_bytes += len(content)
print("Desktop WebP including all visible sample thumbnails (bytes)", photo_bytes)
assert '<script' not in get('/saved')
assert 'name="theme"' in html.split('</header>')[0] and '/preferences' not in html.split('<footer>')[-1]
assert 'name="language"' in html.split('</header>')[0]
prices = [int(x) for x in re.findall(r'<b>¥(\d+)</b>',get('/?sort=low'))]
assert prices and prices == sorted(prices)
data = json.loads(get("/api/studios"))
assert data and "location" not in data[0]
assert "<script" not in get("/studios/" + str(data[0]["id"]))
assert "<article" not in get("/?" + urlencode({"q": "no-matches-b7041cb1"}))
assert 'name="__RequestVerificationToken"' in html
class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

for route in ("publish", "admin"):
    try:
        build_opener(StopRedirect).open(urljoin(base, route),timeout=8)
    except HTTPError as exc:
        assert exc.code == 302 and "/login" in exc.headers["Location"], exc
    else:
        raise AssertionError("Anonymous access to " + route)
print("PASS: SSR, assets, API, details, empty search, protected routes")
