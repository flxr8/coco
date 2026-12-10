
import json
import re
import time
import logging
from pathlib import Path
from urllib.parse import urlparse, urljoin
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests
from bs4 import BeautifulSoup


# ==================================================
# 1. PROJECT PATHS
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SOURCES_FILE = PROJECT_ROOT / "data" / "sources.csv"
OUTPUT_DIR = PROJECT_ROOT / "data" / "raw"
REPORT_FILE = PROJECT_ROOT / "data" / "collection_report.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ==================================================
# 2. CONFIGURATION
# ==================================================

USER_AGENT = "COCO-NewcomerResearch/1.0"

HEADERS = {
    "User-Agent": USER_AGENT
}

REQUEST_DELAY = 2

session = requests.Session()
session.headers.update(HEADERS)

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)


# ==================================================
# 3. CHECK ROBOTS.TXT
# ==================================================

def check_robots(url):
    """Check whether robots.txt permits collection."""

    parsed = urlparse(url)

    robots_url = (
        f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    )

    try:
        response = session.get(
            robots_url,
            timeout=15
        )

        if response.status_code != 200:
            logging.warning(
                f"Could not verify robots.txt: {robots_url}"
            )
            return "unavailable"

        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(response.text.splitlines())

        if parser.can_fetch(USER_AGENT, url):
            return "allowed"

        return "disallowed"

    except requests.RequestException as error:
        logging.warning(
            f"Robots check failed for {url}: {error}"
        )
        return "unavailable"


# ==================================================
# 4. EXTRACT MAIN WEBPAGE CONTENT
# ==================================================

def extract_content(soup):
    """Extract the most likely main article content."""

    unwanted_tags = [
        "script",
        "style",
        "nav",
        "footer",
        "header",
        "noscript",
        "aside",
        "form",
        "button",
        "svg",
        "iframe"
    ]

    for element in soup.find_all(unwanted_tags):
        element.decompose()

    unwanted_keywords = [
        "navigation",
        "navbar",
        "menu",
        "sidebar",
        "footer",
        "header",
        "cookie",
        "banner",
        "advert",
        "social",
        "breadcrumb",
        "pagination",
        "popup",
        "modal"
    ]

    for element in list(soup.find_all(True)):

        if not getattr(element, "attrs", None):
            continue

        element_id = element.get("id") or ""
        element_classes = element.get("class") or []

        identifiers = " ".join([
            str(element_id),
            " ".join(element_classes)
        ]).lower()

        if any(
            keyword in identifiers
            for keyword in unwanted_keywords
        ):
            element.decompose()

    # Find likely main content containers
    candidates = soup.find_all([
        "main",
        "article",
        "div",
        "section"
    ])

    best_candidate = None
    best_score = 0

    for candidate in candidates:

        text = candidate.get_text(" ", strip=True)

        if len(text) < 200:
            continue

        paragraph_text = " ".join(
            paragraph.get_text(" ", strip=True)
            for paragraph in candidate.find_all("p")
        )

        paragraph_length = len(paragraph_text)

        link_text_length = sum(
            len(anchor.get_text(" ", strip=True))
            for anchor in candidate.find_all("a")
        )

        link_ratio = (
            link_text_length / max(len(text), 1)
        )

        score = (
            paragraph_length
            - link_ratio * len(text)
        )

        if score > best_score:
            best_score = score
            best_candidate = candidate

    # Fallback if no suitable container is found
    if best_candidate is None:

        best_candidate = (
            soup.find("main")
            or soup.find("article")
            or soup.body
            or soup
        )

    text = best_candidate.get_text(
        separator="\n",
        strip=True
    )

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ==================================================
# 5. EXTRACT PAGE LINKS
# ==================================================

def extract_links(soup, page_url):
    """Extract links separately from article content."""

    links = []
    seen_urls = set()

    for anchor in soup.find_all("a", href=True):

        link_text = anchor.get_text(" ", strip=True)

        link_url = urljoin(
            page_url,
            anchor["href"]
        )

        if not link_text:
            continue

        if not link_url.startswith(("http://", "https://")):
            continue

        if link_url in seen_urls:
            continue

        seen_urls.add(link_url)

        links.append({
            "text": link_text,
            "url": link_url
        })

    return links


# ==================================================
# 6. COLLECT ONE WEBPAGE
# ==================================================

def collect_page(source):

    url = source["url"]

    logging.info(f"Checking: {url}")

    robots_status = check_robots(url)

    if robots_status == "disallowed":
        return None, "robots_disallowed"

    if robots_status == "unavailable":
        return None, "robots_unavailable"

    try:

        response = session.get(
            url,
            timeout=25,
            allow_redirects=True
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type",
            ""
        )

        if "text/html" not in content_type.lower():
            return None, "not_html"

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        # Extract page title
        title_tag = soup.find("title")

        page_title = (
            title_tag.get_text(strip=True)
            if title_tag
            else source["title"]
        )

        if not page_title:
            page_title = source["title"]

        # Extract article content
        content = extract_content(soup)

        if len(content) < 200:
            return None, "insufficient_content"

        # Extract links
        links = extract_links(
            soup,
            response.url
        )

        document = {
            "title": page_title,
            "category": source["category"],
            "url": response.url,
            "original_url": url,
            "language": source["language"],
            "source_type": source["source_type"],
            "content": content,
            "links": links,
            "collected_at": pd.Timestamp.now().isoformat()
        }

        logging.info(
            f"Extracted {len(content)} characters "
            f"and {len(links)} links"
        )

        return document, "success"

    except requests.RequestException as error:

        logging.error(f"Request failed: {url}")
        logging.error(str(error))

        return None, f"request_error: {str(error)}"

    except Exception as error:

        logging.exception(f"Extraction failed: {url}")

        return None, f"extraction_error: {str(error)}"


# ==================================================
# 7. CREATE SAFE FILENAME
# ==================================================

def create_filename(index, title):

    safe_title = re.sub(
        r"[^a-zA-Z0-9]+",
        "_",
        str(title)
    ).strip("_").lower()

    safe_title = safe_title[:60]

    return f"{index:02d}_{safe_title}.json"


# ==================================================
# 8. MAIN COLLECTION PIPELINE
# ==================================================

def main():

    sources = pd.read_csv(SOURCES_FILE)

    results = []

    print("\nCOCO DATA COLLECTION STARTED")
    print(f"Total registered sources: {len(sources)}")
    print("-" * 50)

    for index, source in sources.iterrows():

        document, status = collect_page(source)

        filename = create_filename(
            index + 1,
            source["title"]
        )

        # Save or update only when extraction succeeds
        if document:

            output_file = OUTPUT_DIR / filename

            with open(
                output_file,
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    document,
                    file,
                    ensure_ascii=False,
                    indent=4
                )

            logging.info(f"Updated: {filename}")

            status = "success"

        results.append({
            "title": source["title"],
            "category": source["category"],
            "url": source["url"],
            "status": status
        })

        time.sleep(REQUEST_DELAY)

    # Save collection report
    report = pd.DataFrame(results)

    report.to_csv(
        REPORT_FILE,
        index=False
    )

    print("\n" + "=" * 50)
    print("COLLECTION SUMMARY")
    print("=" * 50)

    print(report["status"].value_counts())

    print(f"\nReport saved to: {REPORT_FILE}")
    print(f"Documents folder: {OUTPUT_DIR}")


# ==================================================
# 9. RUN PROGRAM
# ==================================================

if __name__ == "__main__":
    main()
