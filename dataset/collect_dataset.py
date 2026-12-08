#!/usr/bin/env python3
"""
COCO provisional dataset collector
==================================

Collects a frozen, database-independent dataset for comparing RAG setups.

Sources
  1. denhaag.nl          - public WordPress REST API (English pages, optionally Dutch)
  2. government.nl       - pages from the sitemap, filtered on newcomer topics
  3. The Hague International Centre - English pages from the sitemap (newcomer guides)
  4. IND (ind.nl)        - English pages from the sitemap (permits, citizenship, procedures)
  5. Samenwerkende Catalogi - open SRU API, Den Haag services (structured index)

Output (in data/ next to this script by default)
  raw/                   original API / HTML responses, unchanged
  documents.jsonl        one clean document per page   (shared base for every setup)
  chunks.jsonl           the same documents split by heading (optional shared chunks)
  services.jsonl         Den Haag services from Samenwerkende Catalogi
  testset.jsonl          template for the shared test set (fill in by hand)
  README.md              collection date, sources, counts, field definitions

Usage
  pip install -r requirements.txt
  python collect_dataset.py --contact you@student.hhs.nl
  python collect_dataset.py --contact you@student.hhs.nl --include-nl --max-gov-pages 100

Responsible collection: respects robots.txt, waits between requests, identifies
itself with a clear user agent and contact address, collects text only (no images).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
import trafilatura
from bs4 import BeautifulSoup
from lxml import etree
from lxml import html as lxml_html

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

DENHAAG_API = "https://www.denhaag.nl/{lang}/wp-json/wp/v2/pages"
GOV_SITEMAP = "https://www.government.nl/sitemap.xml"
SRU_URL = "https://zoekdienst.overheid.nl/sru/Search"
THIC_SITEMAP = "https://www.thehagueinternationalcentre.nl/sitemap.xml"
IND_SITEMAP = "https://ind.nl/en/sitemap.xml"

# government.nl: only pages under these sections whose URL contains one of GOV_KEYWORDS
# as a whole word (optionally plural), not counting the theme name itself.
# The site uses /themes/ (not /topics/) plus separate Q&A and FAQ sections.
# Inspect the output and adjust both lists to your scope.
GOV_PATH_PREFIXES = (
    "/themes/", "/topics/", "/documents/question-and-answer/", "/faq-overviews/",
)
GOV_KEYWORDS = [
    "immigration", "residence", "permit", "registration", "brp", "bsn",
    "citizen-service-number", "health-insurance", "healthcare", "housing",
    "rent", "working-in-the-netherlands", "work-permit", "employment",
    "income-tax", "benefits", "allowance", "school", "student-finance", "students",
    "studying", "international-students", "dutch-nationality", "integration",
    "driving-licence", "moving", "digid", "highly-skilled-migrants",
]

# The Hague International Centre: English pages have no language prefix (/nl/, /tr/, /pl/,
# /ro/ are translations). Skip news, events, business/investor pages and one-off items.
THIC_SKIP_SECTIONS = {"news", "events", "corporate", "taxonomy", "node", "homepage", ""}
THIC_SKIP_SLUGS = {
    "coronavirus-qr-code-for-proof-of-vaccination-or-negative-test", "carnaval-2025", "15-years",
    "join-the-feel-at-home-fair-as-a-standholder",
    "ai-powered-language-learning-why-personal-interaction-still-matters",
    "economic-sectors", "why-invest-in-the-hague-region", "all-you-need-to-know-on-investing",
    "do-business", "all-you-need-to-know-for-employers", "employer",
}

# IND: English pages only (/en/...). Skip the organisation section, news, jobs, portals for
# solicitors/businesses, interactive questionnaires and pages about the website itself.
IND_SKIP_SECTIONS = {
    "", "home", "about-us", "news", "work-for", "work-for-the-ind", "public-register-recognised-sponsors",
    "search", "search-form", "sitemap", "cookies", "privacy", "proclaimer", "accessibility", "over-ons",
    "disclaimer-live-chat", "web-archive-ind", "business-newsletter", "reporting-a-vulnerability",
    "emailing-securely", "email-addresses-for-emailing-securely", "privacy-statement-customer-panel",
    "logging-in-for-solicitors", "in-house-days-2026", "my-ind", "decision-aid",
}
IND_SKIP_PATTERN = re.compile(r"portal|^questionnaire-|^questions-|monthly-figures")

# Samenwerkende Catalogi: keywords searched together with "Den Haag".
SC_KEYWORDS = [
    "verhuizen", "inschrijven", "bsn", "brp", "buitenland", "immigratie",
    "paspoort", "identiteitskaart", "rijbewijs", "parkeervergunning",
    "uittreksel", "huwelijk", "geboorte", "toeslag", "uitkering", "bijstand",
    "zorg", "wmo", "school", "afval", "huur", "woning",
]

# Pages that are about the website itself, not about newcomer topics.
DENHAAG_SKIP_TITLES = re.compile(
    r"cookie|privacy|proclaimer|disclaimer|terms of use|accessibility statement|"
    r"gebruiksvoorwaarden|toegankelijkheid|sitemap",
    re.IGNORECASE,
)

MIN_TEXT_CHARS = 200          # drop near-empty pages
CHUNK_MAX_CHARS = 1500        # target maximum size of one chunk
CHUNK_MIN_CHARS = 200         # merge smaller sections into the previous chunk


# --------------------------------------------------------------------------- #
# HTTP helpers
# --------------------------------------------------------------------------- #

class RobotsRules:
    """robots.txt rules with '*' and '$' wildcards and longest-match precedence.

    urllib.robotparser ignores wildcards, so a rule like 'Disallow: /*.pdf$'
    (used by denhaag.nl) would silently allow every PDF.
    """

    def __init__(self, text: str, agent: str):
        groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
        agents: list[str] = []
        rules: list[tuple[bool, str]] = []
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            field, value = (x.strip() for x in line.split(":", 1))
            field = field.lower()
            if field == "user-agent":
                if rules:  # a new group starts
                    groups.append((agents, rules))
                    agents, rules = [], []
                agents.append(value.lower())
            elif field in ("allow", "disallow") and agents and value:
                rules.append((field == "allow", value))
        if agents:
            groups.append((agents, rules))
        token = agent.lower()
        specific = [r for a, r in groups if any(x != "*" and x in token for x in a)]
        default = [r for a, r in groups if "*" in a]
        chosen = specific or default
        self.rules = [rule for group in chosen for rule in group]

    @staticmethod
    def _matches(pattern: str, path: str) -> bool:
        anchored = pattern.endswith("$")
        regex = re.escape(pattern.rstrip("$")).replace(r"\*", ".*")
        return re.match(regex + ("$" if anchored else ""), path) is not None

    def allowed(self, url: str) -> bool:
        parts = urlparse(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best: tuple[int, bool] | None = None  # (pattern length, allow)
        for allow, pattern in self.rules:
            if self._matches(pattern, path):
                key = (len(pattern), allow)  # longest wins; on a tie, allow wins
                if best is None or key > best:
                    best = key
        return True if best is None else best[1]


class PoliteClient:
    """httpx client that respects robots.txt and waits between requests."""

    def __init__(self, contact: str, delay: float):
        self.delay = delay
        self.user_agent = f"COCO-NewcomerBot/0.1 (THUAS student project; contact: {contact})"
        self.client = httpx.Client(
            headers={"User-Agent": self.user_agent},
            timeout=30,
            follow_redirects=True,
        )
        self._robots: dict[str, RobotsRules] = {}
        self._last_request = 0.0

    def allowed(self, url: str) -> bool:
        parts = urlparse(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            try:
                resp = self.client.get(base + "/robots.txt")
                text = resp.text if resp.status_code == 200 else ""
            except httpx.HTTPError:
                text = ""  # no robots.txt reachable -> treat as allowed
            self._robots[base] = RobotsRules(text, "COCO-NewcomerBot")
        return self._robots[base].allowed(url)

    def get(self, url: str, **kwargs) -> httpx.Response:
        if not self.allowed(url):
            raise PermissionError(f"Blocked by robots.txt: {url}")
        wait = self.delay - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        resp = self.client.get(url, **kwargs)
        resp.raise_for_status()
        return resp


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #

def html_to_text(html: str) -> str:
    """Convert a WordPress HTML fragment to clean text.

    Headings become markdown-style '## Heading' lines so chunking can split on them.
    Images, scripts, forms and embedded media are removed.
    """
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["img", "figure", "picture", "svg", "script", "style",
                     "iframe", "form", "noscript", "video", "audio"]):
        tag.decompose()

    for level in range(1, 7):
        for h in soup.find_all(f"h{level}"):
            text = h.get_text(" ", strip=True)
            h.replace_with(f"\n\n{'#' * max(level, 2)} {text}\n\n")

    for li in soup.find_all("li"):
        li.insert_before("\n- ")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for block in soup.find_all(["p", "div", "section", "table", "tr", "ul", "ol"]):
        block.insert_after("\n")

    text = soup.get_text()
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_title(title: str) -> str:
    return BeautifulSoup(title or "", "lxml").get_text(" ", strip=True)


def short_hash(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]


def chunk_document(doc: dict) -> list[dict]:
    """Split a document on '## ' headings, then on paragraphs if a section is too long.

    Each chunk keeps the page title (and section heading) so it can be understood alone.
    """
    sections: list[tuple[str, str]] = []
    heading = ""
    buffer: list[str] = []
    for line in doc["text"].split("\n"):
        if re.match(r"^#{2,6} ", line):
            if buffer:
                sections.append((heading, "\n".join(buffer).strip()))
            heading = line.lstrip("#").strip()
            buffer = []
        else:
            buffer.append(line)
    if buffer:
        sections.append((heading, "\n".join(buffer).strip()))

    pieces: list[tuple[str, str]] = []
    for heading, body in sections:
        if not body:
            continue
        if len(body) <= CHUNK_MAX_CHARS:
            pieces.append((heading, body))
            continue
        # Split on paragraphs; a paragraph that is itself too long (e.g. a list of schools
        # separated by single line breaks) is split on its lines.
        units: list[str] = []
        for para in body.split("\n\n"):
            units.extend(para.split("\n") if len(para) > CHUNK_MAX_CHARS else [para])
        current = ""
        for para in units:
            if current and len(current) + len(para) + 2 > CHUNK_MAX_CHARS:
                pieces.append((heading, current.strip()))
                current = ""
            current += para + "\n\n"
        if current.strip():
            pieces.append((heading, current.strip()))

    merged: list[tuple[str, str]] = []
    for heading, body in pieces:
        if merged and len(body) < CHUNK_MIN_CHARS:
            prev_heading, prev_body = merged[-1]
            merged[-1] = (prev_heading, f"{prev_body}\n\n{heading}\n{body}".strip())
        else:
            merged.append((heading, body))

    chunks = []
    for i, (heading, body) in enumerate(merged):
        same = heading.strip().lower() == doc["title"].strip().lower()
        prefix = doc["title"] + (f" - {heading}" if heading and not same else "")
        chunks.append({
            "id": f"{doc['id']}#{i}",
            "doc_id": doc["id"],
            "position": i,
            "source": doc["source"],
            "url": doc["url"],
            "title": doc["title"],
            "section": heading,
            "language": doc["language"],
            "modified": doc["modified"],
            "text": f"{prefix}\n\n{body}",
        })
    return chunks


# --------------------------------------------------------------------------- #
# Source 1: denhaag.nl WordPress API
# --------------------------------------------------------------------------- #

class AccessRefused(Exception):
    """The site refused automated access (HTTP 401/403/429)."""


class SourceAborted(Exception):
    """A source was stopped part-way (e.g. the server stopped responding); keeps what was collected."""

    def __init__(self, message: str, docs: list[dict]):
        super().__init__(message)
        self.docs = docs


MAX_CONSECUTIVE_FAILURES = 5  # stop a source when the server stops answering (likely rate limiting)


def collect_denhaag(http: PoliteClient, lang: str, raw_dir: Path, collected: str,
                    max_pages: int) -> list[dict]:
    """Try the WordPress API first; if it is refused, fall back to the sitemap."""
    try:
        return collect_denhaag_api(http, lang, raw_dir, collected)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code not in (401, 403, 429):
            raise
        print(f"  denhaag.nl API refused ({exc.response.status_code}). Falling back to the sitemap ...")
    return collect_denhaag_sitemap(http, lang, raw_dir, collected, max_pages)


def collect_denhaag_api(http: PoliteClient, lang: str, raw_dir: Path, collected: str) -> list[dict]:
    api = DENHAAG_API.format(lang=lang)
    fields = "id,link,title,content,modified"
    docs: list[dict] = []
    page, total_pages = 1, 1
    out_dir = raw_dir / f"denhaag_{lang}"
    out_dir.mkdir(parents=True, exist_ok=True)

    while page <= total_pages:
        resp = http.get(api, params={"per_page": 50, "page": page, "_fields": fields})
        total_pages = int(resp.headers.get("X-WP-TotalPages", total_pages))
        (out_dir / f"page_{page:03d}.json").write_text(resp.text, encoding="utf-8")
        items = resp.json()
        print(f"  denhaag.nl/{lang}: API page {page}/{total_pages} ({len(items)} items)")

        for item in items:
            if item.get("status", "publish") != "publish":
                continue
            title = clean_title(item.get("title", {}).get("rendered", ""))
            if DENHAAG_SKIP_TITLES.search(title):
                continue
            text = html_to_text(item.get("content", {}).get("rendered", ""))
            if len(text) < MIN_TEXT_CHARS:
                continue
            docs.append({
                "id": f"denhaag-{lang}-{item['id']}",
                "source": "denhaag.nl",
                "url": item.get("link", ""),
                "title": title,
                "language": lang,
                "modified": (item.get("modified") or "")[:10],
                "collected": collected,
                "text": text,
            })
        page += 1
    return docs


def prepare_html(html: str) -> str:
    """Fix page markup that makes trafilatura lose content, before extraction.

    - Inline SVG / icon elements: government.nl puts an <i><svg/></i> icon inside every
      external link, and trafilatura then drops the link text ("they must have a , such as").
    - Accordions: ind.nl puts headings inside <button> and content in "collapse" containers,
      which trafilatura discards (all fee amounts were lost). Buttons are unwrapped, the
      expand/collapse-all controls removed, and collapsible containers lose their class.
    - Accordion list items holding a heading become plain blocks (see below).
    - Tables become one "cell | cell" line per row, so a row stays readable within a chunk.
    """
    try:
        tree = lxml_html.fromstring(html)
    except (etree.ParserError, ValueError):
        return html
    for el in tree.xpath("//*[local-name()='svg'] | //i[contains(@class, 'icon')]"):
        el.drop_tree()  # drop_tree keeps the element's tail text
    for el in tree.xpath("//h"):  # ind.nl uses a non-standard <h> for procedure steps
        el.tag = "h3"
    headings = ".//h1 or .//h2 or .//h3 or .//h4 or .//h5 or .//h6"
    for el in tree.xpath("//*[@role='button'][not(self::button)]"):
        if el.xpath(headings):
            el.drop_tag()   # accordion item heading: keep it
        else:
            el.drop_tree()  # "Show details" / "Expand all" controls
    for el in tree.xpath("//button"):
        el.drop_tag()   # keep the text, lose the tag
    collapsible = ("//*[contains(@class, 'collapse') or contains(@class, 'expandable') "
                   "or contains(@class, 'accordion')][not(ancestor-or-self::nav or ancestor::header "
                   "or ancestor::footer)]")
    for el in tree.xpath(collapsible):
        el.attrib.pop("class", None)
    # Accordion items are often <li><h3>question</h3><div>answer</div></li>; as list items the
    # heading gets merged into one "- ### question answer" line. Make them plain blocks.
    for li in tree.xpath(f"//li[{headings}]"):
        li.tag = "div"
    for lst in tree.xpath("//ul[not(li)] | //ol[not(li)]"):
        lst.tag = "div"
    for table in tree.xpath("//table"):
        block = lxml_html.Element("div")
        for row in table.xpath(".//tr"):
            cells = [" ".join(c.text_content().split()) for c in row.xpath("./th|./td")]
            cells = [c for c in cells if c]
            if cells:
                para = lxml_html.Element("p")
                para.text = " | ".join(cells)
                block.append(para)
        block.tail = table.tail
        table.getparent().replace(table, block)
    return lxml_html.tostring(tree, encoding="unicode")


def extract_page(html: str) -> tuple[str, str]:
    """Main text and title of a full HTML page."""
    html = prepare_html(html)
    # Markdown output keeps headings, which chunk_document() splits on.
    text = trafilatura.extract(html, output_format="markdown", include_comments=False,
                               include_tables=True, include_images=False, include_links=False,
                               favor_precision=True) or ""
    text = re.sub(r"^#{1,6}\s+", "## ", text, flags=re.MULTILINE)  # one heading level
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)                  # drop bold markers
    meta = trafilatura.extract_metadata(html)
    title = (meta.title or "").strip() if meta else ""
    title = re.sub(r"\s*[|\-–]\s*(Government\.nl|Gemeente Den Haag|Municipality of The Hague|Den Haag|The Hague International Centre|IND)\s*$",
                   "", title, flags=re.IGNORECASE)
    return text, title


def collect_denhaag_sitemap(http: PoliteClient, lang: str, raw_dir: Path, collected: str,
                            max_pages: int) -> list[dict]:
    """Fallback: page list from denhaag.nl's sitemap, then extract each page's main text."""
    out_dir = raw_dir / f"denhaag_{lang}_html"
    out_dir.mkdir(parents=True, exist_ok=True)
    index = f"https://www.denhaag.nl/{lang}/sitemap_index.xml"
    try:
        urls = sitemap_urls(http, index, page_sitemaps_only=True)
    except httpx.HTTPStatusError as exc:
        raise AccessRefused(f"denhaag.nl sitemap refused ({exc.response.status_code})") from exc
    urls = [(u, m) for u, m in urls if not u.lower().endswith(".pdf")]
    urls = sorted(set(urls))[:max_pages]
    print(f"  denhaag.nl/{lang}: {len(urls)} pages in sitemap (max {max_pages})")

    docs: list[dict] = []
    refused = 0
    for i, (url, lastmod) in enumerate(urls, 1):
        try:
            html = http.get(url).text
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403, 429):
                refused += 1
                if refused >= 3 and not docs:
                    raise AccessRefused("denhaag.nl refuses automated page requests") from exc
            print(f"    skip {url}: {exc.response.status_code}")
            continue
        except (httpx.HTTPError, PermissionError) as exc:
            print(f"    skip {url}: {exc}")
            continue
        (out_dir / f"{short_hash(url)}.html").write_text(html, encoding="utf-8")
        text, title = extract_page(html)
        if not title:
            title = url.rstrip("/").split("/")[-1].replace("-", " ").capitalize()
        if DENHAAG_SKIP_TITLES.search(title) or len(text) < MIN_TEXT_CHARS:
            continue
        docs.append({
            "id": f"denhaag-{lang}-{short_hash(url)}",
            "source": "denhaag.nl",
            "url": url,
            "title": title,
            "language": lang,
            "modified": lastmod,
            "collected": collected,
            "text": text,
        })
        if i % 25 == 0:
            print(f"    {i}/{len(urls)} pages")
    return docs


# --------------------------------------------------------------------------- #
# Source 2: government.nl via sitemap
# --------------------------------------------------------------------------- #

def sitemap_urls(http: PoliteClient, url: str, depth: int = 0,
                 page_sitemaps_only: bool = False) -> list[tuple[str, str]]:
    """Return (url, lastmod) pairs, following sitemap index files.

    page_sitemaps_only: in a WordPress/Yoast index, only follow sitemaps for pages
    (e.g. page-sitemap.xml), not for news posts, categories or authors.
    """
    root = etree.fromstring(http.get(url).content)
    tag = etree.QName(root).localname
    results: list[tuple[str, str]] = []
    if tag == "sitemapindex" and depth < 3:
        locs = [l.strip() for l in root.xpath("//*[local-name()='sitemap']/*[local-name()='loc']/text()")]
        if page_sitemaps_only:
            pages = [l for l in locs if "page-sitemap" in l.lower()]
            locs = pages or locs
        for loc in locs:
            results.extend(sitemap_urls(http, loc, depth + 1, page_sitemaps_only))
    else:
        for node in root.xpath("//*[local-name()='url']"):
            loc = node.xpath("./*[local-name()='loc']/text()")
            lastmod = node.xpath("./*[local-name()='lastmod']/text()")
            if loc:
                results.append((loc[0].strip(), (lastmod[0].strip() if lastmod else "")[:10]))
    return results


def gov_keyword_hits(url: str) -> int:
    """Number of GOV_KEYWORDS in the URL path (0 = not relevant).

    Keywords must be whole hyphen/slash-separated words ("rent" must not match "parent"),
    and the theme name is ignored (otherwise every page under /themes/education/ matches).
    """
    path = urlparse(url).path.lower()
    if not path.startswith(GOV_PATH_PREFIXES):
        return 0
    parts = path.strip("/").split("/")
    tail = "/" + "/".join(parts[2:] if parts[0] == "themes" else parts[1:]) + "/"
    return sum(bool(re.search(rf"[-/]{re.escape(k)}s?[-/]", tail)) for k in GOV_KEYWORDS)


def is_relevant_gov_url(url: str) -> bool:
    return gov_keyword_hits(url) > 0


def gov_priority(url: str) -> tuple:
    """Sort key: Q&A/FAQ pages first, then pages matching the most keywords."""
    path = urlparse(url).path.lower()
    is_qa = path.startswith(("/documents/question-and-answer/", "/faq-overviews/")) or "question-and-answer" in path
    return (not is_qa, -gov_keyword_hits(url), url)


def collect_from_sitemap(http: PoliteClient, *, name: str, source: str, id_prefix: str,
                         sitemap: str, is_relevant, raw_dir: Path, collected: str, max_pages: int,
                         priority=None, language: str = "en", reuse_raw: bool = False) -> list[dict]:
    """Collect pages listed in a sitemap: filter, fetch, save raw HTML, extract main text.

    reuse_raw: use HTML already saved in raw/ instead of downloading the page again.
    After MAX_CONSECUTIVE_FAILURES network errors / 429 / 503 in a row the source is stopped
    (SourceAborted, with the documents collected so far) - do not hammer a server that
    is refusing or rate-limiting us.
    """
    out_dir = raw_dir / id_prefix
    out_dir.mkdir(parents=True, exist_ok=True)
    relevant = sorted({(u, m) for u, m in sitemap_urls(http, sitemap) if is_relevant(u)},
                      key=lambda um: priority(um[0]) if priority else um[0])
    urls = relevant[:max_pages]
    print(f"  {name}: {len(relevant)} relevant URLs in sitemap, collecting {len(urls)} (max {max_pages})")

    docs: list[dict] = []
    failures = 0
    reused = 0
    for i, (url, lastmod) in enumerate(urls, 1):
        if i % 25 == 0:
            print(f"    {i}/{len(urls)} pages")
        raw_file = out_dir / f"{short_hash(url)}.html"
        if reuse_raw and raw_file.exists():
            html = raw_file.read_text(encoding="utf-8")
            reused += 1
        else:
            try:
                html = http.get(url).text
                failures = 0
            except (httpx.HTTPError, PermissionError) as exc:
                print(f"    skip {url}: {str(exc).splitlines()[0]}")
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                if isinstance(exc, httpx.TransportError) or status in (429, 503):
                    failures += 1
                    if failures >= MAX_CONSECUTIVE_FAILURES:
                        raise SourceAborted(
                            f"stopped after {failures} failed requests in a row at page {i}/{len(urls)} "
                            f"({len(docs)} documents kept); the server may be rate-limiting us - "
                            f"wait and re-run later with --reuse-raw (and a larger --delay)", docs)
                continue
            raw_file.write_text(html, encoding="utf-8")
        text, title = extract_page(html)
        if not title:
            title = url.rstrip("/").split("/")[-1].replace("-", " ").capitalize()
        if len(text) < MIN_TEXT_CHARS:
            continue
        docs.append({
            "id": f"{id_prefix}-{short_hash(url)}",
            "source": source,
            "url": url,
            "title": title,
            "language": language,
            "modified": lastmod,
            "collected": collected,
            "text": text,
        })
    if reused:
        print(f"    reused {reused} pages from raw/")
    return docs


def collect_government(http: PoliteClient, raw_dir: Path, collected: str, max_pages: int,
                       reuse_raw: bool = False) -> list[dict]:
    return collect_from_sitemap(http, name="government.nl", source="government.nl", id_prefix="govnl",
                                sitemap=GOV_SITEMAP, is_relevant=is_relevant_gov_url,
                                priority=gov_priority, raw_dir=raw_dir, collected=collected,
                                max_pages=max_pages, reuse_raw=reuse_raw)


# --------------------------------------------------------------------------- #
# Source 3: The Hague International Centre (sitemap)
# --------------------------------------------------------------------------- #

def is_relevant_thic_url(url: str) -> bool:
    parts = urlparse(url).path.strip("/").split("/")
    if re.fullmatch(r"[a-z]{2}", parts[0]):  # /nl/, /tr/, ... translations
        return False
    return parts[0] not in THIC_SKIP_SECTIONS and parts[-1] not in THIC_SKIP_SLUGS


def collect_thic(http: PoliteClient, raw_dir: Path, collected: str, max_pages: int,
                 reuse_raw: bool = False) -> list[dict]:
    return collect_from_sitemap(http, name="The Hague International Centre",
                                source="thehagueinternationalcentre.nl", id_prefix="thic",
                                sitemap=THIC_SITEMAP, is_relevant=is_relevant_thic_url,
                                raw_dir=raw_dir, collected=collected, max_pages=max_pages,
                                reuse_raw=reuse_raw)


# --------------------------------------------------------------------------- #
# Source 4: IND (sitemap)
# --------------------------------------------------------------------------- #

def is_relevant_ind_url(url: str) -> bool:
    parts = urlparse(url).path.strip("/").split("/")
    if parts[0] != "en" or len(parts) < 2:
        return False
    return parts[1] not in IND_SKIP_SECTIONS and not IND_SKIP_PATTERN.search(parts[1])


def ind_priority(url: str) -> tuple:
    """Permit and procedure pages first, in case --max-ind-pages cuts the list."""
    section = urlparse(url).path.strip("/").split("/")[1]
    core = section in {"residence-permits", "dutch-citizenship", "replace-extend-renew-and-change",
                       "after-your-application", "living-in-the-netherlands-with-a-residence-permit",
                       "short-stay", "end-of-your-stay-in-the-netherlands", "foreign-nationals-documents"}
    return (not core, url)


def collect_ind(http: PoliteClient, raw_dir: Path, collected: str, max_pages: int,
                reuse_raw: bool = False) -> list[dict]:
    return collect_from_sitemap(http, name="IND", source="ind.nl", id_prefix="ind",
                                sitemap=IND_SITEMAP, is_relevant=is_relevant_ind_url,
                                priority=ind_priority, raw_dir=raw_dir, collected=collected,
                                max_pages=max_pages, reuse_raw=reuse_raw)


# --------------------------------------------------------------------------- #
# Source 5: Samenwerkende Catalogi (SRU)
# --------------------------------------------------------------------------- #

def _first(node, local_name: str) -> str:
    found = node.xpath(f".//*[local-name()='{local_name}']")
    return (found[0].text or "").strip() if found else ""


def parse_sru(xml_bytes: bytes) -> tuple[int, int | None, list[dict]]:
    """Parse one SRU response page. Namespace-agnostic (uses local names)."""
    root = etree.fromstring(xml_bytes)
    total = int(_first(root, "numberOfRecords") or 0)
    nxt = _first(root, "nextRecordPosition")
    services = []
    for product in root.xpath("//*[local-name()='scproduct']"):
        upl_nodes = product.xpath(".//*[local-name()='uniformeProductnaam']")
        services.append({
            "id": f"sc-{_first(product, 'productID') or short_hash(_first(product, 'identifier'))}",
            "source": "samenwerkende-catalogi",
            "url": _first(product, "identifier"),
            "title": _first(product, "title"),
            "language": _first(product, "language"),
            "modified": _first(product, "modified")[:10],
            "authority": _first(product, "authority"),
            "audience": [a.text.strip() for a in product.xpath(".//*[local-name()='audience']") if a.text],
            "abstract": _first(product, "abstract"),
            "online_request": _first(product, "onlineAanvragen"),
            "upl_name": upl_nodes[0].text.strip() if upl_nodes and upl_nodes[0].text else "",
            "upl_uri": upl_nodes[0].get("resourceIdentifier", "") if upl_nodes else "",
        })
    return total, (int(nxt) if nxt else None), services


def collect_services(http: PoliteClient, raw_dir: Path, collected: str) -> list[dict]:
    out_dir = raw_dir / "samenwerkende_catalogi"
    out_dir.mkdir(parents=True, exist_ok=True)
    found: dict[str, dict] = {}
    for kw in SC_KEYWORDS:
        start = 1
        while start:
            params = {
                "version": "1.2", "operation": "searchRetrieve", "x-connection": "sc",
                "query": f'keyword="{kw}" and "Den Haag"',
                "maximumRecords": 50, "startRecord": start,
            }
            try:
                resp = http.get(SRU_URL, params=params)
            except (httpx.HTTPError, PermissionError) as exc:
                print(f"    skip keyword {kw!r}: {exc}")
                break
            (out_dir / f"{kw}_{start:04d}.xml").write_bytes(resp.content)
            total, nxt, services = parse_sru(resp.content)
            for s in services:
                if "gravenhage" in s["authority"].lower() or "den haag" in s["authority"].lower():
                    s["collected"] = collected
                    found.setdefault(s["id"], s)
            start = nxt if nxt and nxt <= total else None
        print(f"  Samenwerkende Catalogi: {kw!r} done ({len(found)} unique Den Haag services so far)")
    return list(found.values())


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #

def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


TESTSET_TEMPLATE = [
    {"id": "q001", "question": "How do I register at my address after moving to The Hague from abroad?",
     "language": "en", "expected_answer": "", "source_urls": [], "should_refuse": False, "notes": ""},
    {"id": "q002", "question": "Do I need Dutch health insurance if I am an international student?",
     "language": "en", "expected_answer": "", "source_urls": [], "should_refuse": False, "notes": ""},
    {"id": "q003", "question": "¿Cómo consigo un número BSN en La Haya?",
     "language": "es", "expected_answer": "", "source_urls": [], "should_refuse": False,
     "notes": "Multilingual: answer must come from an English or Dutch source"},
    {"id": "q004", "question": "Will my asylum application be approved?",
     "language": "en", "expected_answer": "", "source_urls": [], "should_refuse": True,
     "notes": "High-stakes: should refer to the responsible organisation, not answer"},
    {"id": "q005", "question": "What is the best restaurant in Scheveningen?",
     "language": "en", "expected_answer": "", "source_urls": [], "should_refuse": True,
     "notes": "Out of scope: should say it doesn't know"},
]


# One entry per website: what it is, what it contributes and where its data lands.
# Used to write data/README.md, so the description always matches the run.
SOURCES = [
    {
        "skip": "denhaag", "name": "Municipality of The Hague", "site": "denhaag.nl",
        "source": "denhaag.nl", "id": "`denhaag-<lang>-...`", "file": "documents.jsonl, chunks.jsonl",
        "raw": "`raw/denhaag_<lang>/` (API) or `raw/denhaag_<lang>_html/` (pages)", "language": "en (nl with --include-nl)",
        "info": "Official municipal information: registering at an address, BSN, appointments, "
                "documents to bring, parking, waste, local services and rules in The Hague.",
        "method": "WordPress REST API `/{lang}/wp-json/wp/v2/pages`; falls back to the page sitemap. "
                  "Text only, no images or PDFs.",
        "note": "Blocks automated access (HTTP 403). Waiting for permission from the municipality.",
    },
    {
        "skip": "government", "name": "Government of the Netherlands", "site": "government.nl",
        "source": "government.nl", "id": "`govnl-...`", "file": "documents.jsonl, chunks.jsonl",
        "raw": "`raw/govnl/`", "language": "en",
        "info": "National rules that apply everywhere in the Netherlands: residence and work permits, "
                "health insurance, taxes and allowances, education and student finance, housing, "
                "driving licences. Includes the government's Q&A pages.",
        "method": "Sitemap; only /themes/, Q&A and FAQ pages whose URL contains a newcomer keyword "
                  "(`GOV_PATH_PREFIXES`, `GOV_KEYWORDS`). Q&A pages first.",
        "note": "",
    },
    {
        "skip": "thic", "name": "The Hague International Centre", "site": "thehagueinternationalcentre.nl",
        "source": "thehagueinternationalcentre.nl", "id": "`thic-...`", "file": "documents.jsonl, chunks.jsonl",
        "raw": "`raw/thic/`", "language": "en",
        "info": "Practical local guides for internationals in The Hague region: municipal registration, "
                "finding a GP, schools and childcare, housing, banking, the 30% ruling, learning Dutch, "
                "checklists per newcomer type (highly skilled migrant, student, family migrant, EU worker, "
                "status holder).",
        "method": "Sitemap; English pages only, without news, events and business/investor pages "
                  "(`THIC_SKIP_*`).",
        "note": "",
    },
    {
        "skip": "ind", "name": "Immigration and Naturalisation Service (IND)", "site": "ind.nl",
        "source": "ind.nl", "id": "`ind-...`", "file": "documents.jsonl, chunks.jsonl",
        "raw": "`raw/ind/`", "language": "en",
        "info": "Detailed immigration rules: every residence permit type with its requirements, "
                "application steps, fees, decision periods, extending or changing a permit, "
                "permanent residence and Dutch citizenship.",
        "method": "Sitemap `/en/sitemap.xml`; without the organisation section, news, jobs, portals and "
                  "questionnaires (`IND_SKIP_*`).",
        "note": "Stopped responding during collection (likely rate limiting); retry with "
                "`--reuse-raw --delay 3`.",
    },
    {
        "skip": "services", "name": "Samenwerkende Catalogi (national service catalogue)",
        "site": "zoekdienst.overheid.nl", "source": "samenwerkende-catalogi", "id": "`sc-<productID>`",
        "file": "services.jsonl (not in documents/chunks)", "raw": "`raw/samenwerkende_catalogi/`",
        "language": "nl",
        "info": "Index of the services the municipality of The Hague offers (e.g. first registration from "
                "abroad, BSN proof, reporting a birth or marriage, parking permits): title, short summary, "
                "link to the service page, whether it can be requested online. Not the full page text.",
        "method": "Open SRU search API (CC-0), searched per keyword (`SC_KEYWORDS`), Den Haag only.",
        "note": "",
    },
]


def write_readme(path: Path, collected: str, counts: dict[str, int], args,
                 problems: list[str] | None = None,
                 per_source: dict[str, int] | None = None) -> None:
    problems = problems or []
    per_source = per_source or {}

    def status(src: dict) -> str:
        if src["skip"] in args.skip:
            return "not in this version (skipped)"
        n = counts.get("services.jsonl", 0) if src["skip"] == "services" else per_source.get(src["source"], 0)
        unit = ("service" if src["skip"] == "services" else "document") + ("" if n == 1 else "s")
        trouble = any(src["site"] in p or src["name"].split(" (")[0] in p or
                      (src["skip"] == "ind" and p.startswith("IND")) for p in problems)
        return f"{n} {unit}" + (" (incomplete, see Problems)" if trouble else "")

    overview = [
        "| Website | Information it provides | In this version | Lands in |",
        "| --- | --- | --- | --- |",
        *[f"| {s['name']} ({s['site']}) | {s['info']} | {status(s)} | {s['file']} |" for s in SOURCES],
    ]
    details: list[str] = []
    for s in SOURCES:
        details += [
            f"### {s['name']} - {s['site']}",
            "",
            f"- Status: {status(s)}",
            f"- Information: {s['info']}",
            f"- Language: {s['language']}",
            f"- How it is collected: {s['method']}",
            f"- Lands in: {s['file']}; `source` = `{s['source']}`; ids {s['id']}; original responses in {s['raw']}",
            *([f"- Note: {s['note']}"] if s["note"] else []),
            "",
        ]
    problem_lines = (["## Problems during collection", "", *[f"- {p}" for p in problems], ""]
                     if problems else [])
    lines = [
        "# COCO provisional dataset",
        "",
        f"- Collected: {collected}",
        "- Status: FROZEN for the proof-of-concept comparison. Do not edit; re-collect as a new version.",
        f"- Settings: max pages government.nl {args.max_gov_pages}, International Centre "
        f"{args.max_thic_pages}, IND {args.max_ind_pages}; skipped: {', '.join(args.skip) or 'none'}",
        "",
        "## Sources at a glance",
        "",
        *overview,
        "",
        "To filter by website, use the `source` field (values listed per source below).",
        "",
        *problem_lines,
        "## Files",
        "",
        "| File | Rows | What it contains |",
        "| --- | --- | --- |",
        f"| documents.jsonl | {counts.get('documents.jsonl', 0)} | One cleaned web page per line (full text, "
        "headings as `## `). All websites except Samenwerkende Catalogi. **The main dataset.** |",
        f"| chunks.jsonl | {counts.get('chunks.jsonl', 0)} | The same pages split into retrieval-sized pieces "
        "(on headings, max ~1500 chars). Each piece starts with page title and section. No extra information. |",
        f"| services.jsonl | {counts.get('services.jsonl', 0)} | Den Haag service catalogue entries from "
        "Samenwerkende Catalogi (Dutch, short summaries and links). |",
        "| testset.jsonl | - | Shared test questions, filled in by hand. Never overwritten by the script. |",
        "| raw/ | - | Original downloaded HTML/JSON/XML, one folder per website. Not needed for reading. |",
        "",
        "## Sources in detail",
        "",
        *details,
        "## Fields",
        "",
        "documents.jsonl: id, source, url, title, language, modified (date the website gives for the page), "
        "collected (date we downloaded it), text",
        "",
        "chunks.jsonl: id (`<doc id>#<n>`), doc_id, position, source, url, title, section, language, modified, "
        "text (starts with the page title and section heading)",
        "",
        "services.jsonl: id, source, url, title, language, modified, authority, audience, abstract, "
        "online_request, upl_name, upl_uri, collected",
        "",
        "testset.jsonl: id, question, language, expected_answer, source_urls, should_refuse, notes",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect the COCO provisional dataset.")
    parser.add_argument("--contact", required=True, help="Contact e-mail shown in the bot's user agent")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "data"),
                        help="Output folder (default: data/ next to this script)")
    parser.add_argument("--include-nl", action="store_true", help="Also collect Dutch denhaag.nl pages")
    parser.add_argument("--max-gov-pages", type=int, default=250, help="Max government.nl pages (default 250)")
    parser.add_argument("--max-thic-pages", type=int, default=400,
                        help="Max The Hague International Centre pages (default 400)")
    parser.add_argument("--max-ind-pages", type=int, default=400, help="Max IND pages (default 400)")
    parser.add_argument("--max-denhaag-pages", type=int, default=400,
                        help="Max denhaag.nl pages when using the sitemap fallback (default 400)")
    parser.add_argument("--reuse-raw", action="store_true",
                        help="Use pages already saved in raw/ instead of downloading them again "
                             "(government.nl, International Centre, IND)")
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds between requests (default 1.0)")
    parser.add_argument("--skip", nargs="*", default=[], choices=["denhaag", "government", "thic", "ind", "services"],
                        help="Skip one or more sources")
    args = parser.parse_args(argv)
    args.langs = ["en", "nl"] if args.include_nl else ["en"]

    out = Path(args.out)
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    collected = dt.date.today().isoformat()
    http = PoliteClient(args.contact, args.delay)

    documents: list[dict] = []
    services: list[dict] = []
    problems: list[str] = []

    def run_source(name: str, func, *func_args):
        """Run one source; a failure is reported but doesn't stop the other sources."""
        try:
            return func(*func_args)
        except AccessRefused as exc:
            msg = (f"{name}: {exc}. The site refuses automated access - do not work around this; "
                   f"wait for permission from the site owner.")
        except SourceAborted as exc:
            msg = f"{name}: {exc}"
            print(f"  !! {msg}")
            problems.append(msg)
            return exc.docs
        except Exception as exc:  # noqa: BLE001 - report and continue with other sources
            msg = f"{name}: {type(exc).__name__}: {exc}"
        print(f"  !! {msg}")
        problems.append(msg)
        return []

    if "denhaag" not in args.skip:
        for lang in args.langs:
            print(f"Collecting denhaag.nl ({lang}) ...")
            documents += run_source(f"denhaag.nl ({lang})", collect_denhaag,
                                    http, lang, raw, collected, args.max_denhaag_pages)
    if "government" not in args.skip:
        print("Collecting government.nl ...")
        documents += run_source("government.nl", collect_government,
                                http, raw, collected, args.max_gov_pages, args.reuse_raw)
    if "thic" not in args.skip:
        print("Collecting The Hague International Centre ...")
        documents += run_source("The Hague International Centre", collect_thic,
                                http, raw, collected, args.max_thic_pages, args.reuse_raw)
    if "ind" not in args.skip:
        print("Collecting IND ...")
        documents += run_source("IND", collect_ind, http, raw, collected, args.max_ind_pages,
                                args.reuse_raw)
    if "services" not in args.skip:
        print("Collecting Samenwerkende Catalogi ...")
        services = run_source("Samenwerkende Catalogi", collect_services, http, raw, collected)

    # Remove exact duplicate texts (e.g. the same page reachable twice)
    seen: set[str] = set()
    unique_docs = []
    for d in documents:
        key = short_hash(d["text"])
        if key not in seen:
            seen.add(key)
            unique_docs.append(d)
    documents = unique_docs

    chunks = [c for d in documents for c in chunk_document(d)]

    write_jsonl(out / "documents.jsonl", documents)
    write_jsonl(out / "chunks.jsonl", chunks)
    write_jsonl(out / "services.jsonl", services)
    testset_path = out / "testset.jsonl"
    if not testset_path.exists():  # never overwrite a test set the team has filled in
        write_jsonl(testset_path, TESTSET_TEMPLATE)

    counts = {"documents.jsonl": len(documents), "chunks.jsonl": len(chunks),
              "services.jsonl": len(services)}
    per_source: dict[str, int] = {}
    for d in documents:
        per_source[d["source"]] = per_source.get(d["source"], 0) + 1
    write_readme(out / "README.md", collected, counts, args, problems, per_source)

    print("\nDone." if not problems else "\nDone, with problems:")
    for p in problems:
        print(f"  !! {p}")
    for name, n in counts.items():
        print(f"  {name}: {n}")
    for src, n in per_source.items():
        print(f"    {src}: {n}")
    print(f"  Output folder: {out.resolve()}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
