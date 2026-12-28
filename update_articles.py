"""Adds new Substack posts to the Articles section of index.html.

Keeps the 3 newest articles, so each new post pushes out the oldest one.
Run by .github/workflows/site.yml. Needs only Python 3.
"""
import html, json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime
from email.utils import parsedate_to_datetime

FEEDS = os.environ.get("FEED_URL", "https://rabelmervin.substack.com/feed").split()
PAGE = os.environ.get("PAGE", "index.html")
KEEP = 3
START, END = "<!-- ARTICLES:START -->", "<!-- ARTICLES:END -->"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (site article updater)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def from_feed(feed):
    for item in ET.fromstring(get(feed)).iter("item"):
        yield item.findtext("title"), item.findtext("link"), parsedate_to_datetime(item.findtext("pubDate")).date()


def from_rss2json(feed):
    data = json.loads(get("https://api.rss2json.com/v1/api.json?rss_url=" + urllib.parse.quote(feed, safe="")))
    if data.get("status") != "ok":
        raise RuntimeError(data.get("message", "rss2json failed"))
    for i in data["items"]:
        yield html.unescape(i["title"]), i["link"], datetime.fromisoformat(i["pubDate"]).date()


def posts():
    found, read = [], 0
    for feed in FEEDS:
        # Substack sometimes blocks cloud servers, so there is a second route to the same feed.
        for source in (from_feed, from_rss2json):
            try:
                found += list(source(feed))
                read += 1
                break
            except Exception as e:
                print(f"{source.__name__} failed for {feed}: {e}", file=sys.stderr)
    if not read:
        sys.exit("Could not read any Substack feed. The page was left as it is.")
    return found


def row(title, link, day):
    title = html.escape(" ".join(title.split()))
    link = html.escape(link, quote=True)
    return (f'<li data-date="{day}"><b><a href="{link}" target="_blank" rel="noopener">{title}</a></b>'
            f'<span>Substack · {day.day} {day:%b %Y} · <a class="learn" href="{link}" target="_blank" '
            f'rel="noopener" aria-label="Read {title}">Read ↗</a></span></li>')


page = open(PAGE, encoding="utf-8").read()
if page.count(START) != 1 or page.count(END) != 1:
    sys.exit(f"{PAGE} must contain {START} and {END} once each.")
before, rest = page.split(START)
block, after = rest.split(END)

# Only articles from the Substacks in FEEDS stay on the page, so a closed one leaves no dead links.
hosts = {urllib.parse.urlsplit(f).netloc for f in FEEDS}
articles = {}  # link -> (date, row)
for li in re.findall(r"<li data-date=.*?</li>", block, re.S):
    day = date.fromisoformat(re.search(r'data-date="([^"]+)"', li)[1])
    link = html.unescape(re.search(r'href="([^"]+)"', li)[1])
    if urllib.parse.urlsplit(link).netloc in hosts:
        articles[link] = (day, li)
for title, link, day in posts():
    if title and link and link.startswith("https://"):
        articles[link] = (day, row(title, link, day))

newest = sorted(articles.values(), key=lambda a: a[0], reverse=True)[:KEEP]
new_page = before + START + "\n" + "\n".join(li for _, li in newest) + "\n" + END + after
if new_page == page:
    print("No new articles.")
else:
    open(PAGE, "w", encoding="utf-8").write(new_page)
    print("Articles updated.")
