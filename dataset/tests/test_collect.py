"""Offline end-to-end test of collect_dataset.py using mocked HTTP responses."""
import json
import sys
import tempfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import collect_dataset as cd  # noqa: E402

LONG = " ".join(["Newcomers must register with the municipality within five days of arrival."] * 6)

WP_PAGE = [
    {"id": 101, "link": "https://www.denhaag.nl/en/registering/", "status": "publish",
     "modified": "2026-10-01T10:00:00",
     "title": {"rendered": "Registering at an address &amp; BSN"},
     "content": {"rendered": f"<p>{LONG}</p><h2>What to bring</h2><ul><li>Passport</li><li>Rental contract</li></ul>"
                             f"<img src='x.jpg'><h3>Appointment</h3><p>{LONG}</p><script>alert(1)</script>"}},
    {"id": 102, "link": "https://www.denhaag.nl/en/cookies/", "status": "publish", "modified": "2025-12-16T11:38:13",
     "title": {"rendered": "Cookie statement from the Municipality of The Hague"},
     "content": {"rendered": f"<p>{LONG}</p>"}},
    {"id": 103, "link": "https://www.denhaag.nl/en/empty/", "status": "publish", "modified": "2026-01-01T00:00:00",
     "title": {"rendered": "Short page"}, "content": {"rendered": "<p>Hi</p>"}},
]

SITEMAP_INDEX = """<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>https://www.government.nl/sitemap-1.xml</loc></sitemap></sitemapindex>"""
SITEMAP_1 = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://www.government.nl/themes/family-health-and-care/health-insurance/do-i-need</loc><lastmod>2026-05-01</lastmod></url>
<url><loc>https://www.government.nl/ministries/ministry-of-defence/organisation</loc><lastmod>2026-05-01</lastmod></url>
<url><loc>https://www.government.nl/latest/news/health-insurance-news</loc></url>
</urlset>"""
GOV_HTML = f"""<html><head><title>Do I need health insurance? | Government.nl</title></head>
<body><nav>Menu Home Topics</nav><main><article><h1>Do I need health insurance?</h1>
<p>{LONG.replace('register with the municipality', 'take out Dutch basic health insurance')}</p>
<h2>Who needs it</h2>
<p>You must have a <a class="link-with-icon" rel="external" href="https://ind.nl/en"><i class="svg-icon external-link"
aria-hidden="true"><svg viewBox="0 0 448 512"><path d="M403"/></svg></i>reason to live in the Netherlands</a>, such as work.</p>
<p>{LONG}</p></article></main><footer>Footer links</footer></body></html>"""

THIC_BASE = "https://www.thehagueinternationalcentre.nl"
THIC_SITEMAP = f"""<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>{THIC_BASE}/relocating/registration-procedure/municipal-registration</loc><lastmod>2026-06-02T09:00:00+01:00</lastmod></url>
<url><loc>{THIC_BASE}/nl/node/123</loc><lastmod>2026-06-02</lastmod></url>
<url><loc>{THIC_BASE}/news/2026-08/some-news</loc><lastmod>2026-08-01</lastmod></url>
<url><loc>{THIC_BASE}/corporate/why-invest-in-the-hague</loc><lastmod>2026-08-01</lastmod></url>
</urlset>"""
THIC_HTML = f"""<html><head><title>Municipal registration | The Hague International Centre</title></head>
<body><header>Skip to main content</header><main><h1>Municipal registration</h1>
<p>{LONG}</p><h2>When do I need to register?</h2><p>{LONG}</p></main></body></html>"""

IND_SITEMAP = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://ind.nl/en/residence-permits/work/highly-skilled-migrant</loc><lastmod>2026-11-20</lastmod></url>
<url><loc>https://ind.nl/en/about-us/our-organisation</loc><lastmod>2026-11-20</lastmod></url>
<url><loc>https://ind.nl/nl/verblijfsvergunningen/werk/kennismigrant</loc><lastmod>2026-11-20</lastmod></url>
<url><loc>https://ind.nl/en/questionnaire-document-overview-partner-with-mvv</loc></url>
</urlset>"""
IND_HTML = f"""<html><head><title>Highly skilled migrant | IND</title></head><body><main>
<h1>Highly skilled migrant</h1><p>{LONG}</p>
<div class="accordion"><a class="accordion__toggler" role="button">Show details</a>
<ul class="accordion__content"><li class="accordion-item">
<a class="accordion-item__heading" role="button"><h>1. Check requirements</h></a>
<div class="accordion-item__content"><p>{LONG}</p></div></li></ul></div>
<h2>Costs</h2><div class="ind-accordion"><div class="ind-expandable"><h3 class="ind-expandable__heading">
<button class="ind-expandable__button" type="button">Residence permit work</button></h3>
<div class="ind-expandable__collapse ind-collapse"><table><tbody>
<tr><td>Highly skilled migrant</td><td>&euro; 423,00</td></tr></tbody></table></div></div></div>
</main></body></html>"""

SRU_XML = b"""<?xml version="1.0"?>
<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/">
<srw:version>1.2</srw:version><srw:numberOfRecords>2</srw:numberOfRecords>
<srw:records>
<srw:record><srw:recordData><gzd xmlns="http://standaarden.overheid.nl/sru"><originalData>
<overheidproduct:scproduct xmlns:overheidproduct="http://standaarden.overheid.nl/product/terms/"
  xmlns:dcterms="http://purl.org/dc/terms/" xmlns:overheid="http://standaarden.overheid.nl/owms/terms/" owms-version="4.0">
<overheidproduct:meta><overheidproduct:owmskern>
<dcterms:identifier>https://www.denhaag.nl/nl/verhuizen-en-migratie/opnieuw-inschrijven-in-de-brp-u-heeft-al-een-bsn/</dcterms:identifier>
<dcterms:title>Opnieuw inschrijven in de BRP (u heeft al een bsn)</dcterms:title>
<dcterms:language>nl</dcterms:language><dcterms:modified>2026-09-17</dcterms:modified>
<overheid:authority scheme="overheid:Gemeente">'s-Gravenhage</overheid:authority>
</overheidproduct:owmskern><overheidproduct:owmsmantel>
<dcterms:audience scheme="overheid:Doelgroep">particulier</dcterms:audience>
<dcterms:abstract>Verhuist u vanuit het buitenland terug naar Den Haag?</dcterms:abstract>
</overheidproduct:owmsmantel><overheidproduct:scmeta>
<overheidproduct:productID>18301</overheidproduct:productID>
<overheidproduct:onlineAanvragen>ja</overheidproduct:onlineAanvragen>
<overheidproduct:uniformeProductnaam scheme="overheid:UniformeProductnaam"
  resourceIdentifier="http://standaarden.overheid.nl/owms/terms/UPL-naam_nog_niet_beschikbaar">UPL-naam nog niet beschikbaar</overheidproduct:uniformeProductnaam>
</overheidproduct:scmeta></overheidproduct:meta></overheidproduct:scproduct>
</originalData></gzd></srw:recordData></srw:record>
<srw:record><srw:recordData><gzd xmlns="http://standaarden.overheid.nl/sru"><originalData>
<overheidproduct:scproduct xmlns:overheidproduct="http://standaarden.overheid.nl/product/terms/"
  xmlns:dcterms="http://purl.org/dc/terms/" xmlns:overheid="http://standaarden.overheid.nl/owms/terms/">
<overheidproduct:meta><overheidproduct:owmskern>
<dcterms:identifier>https://www.rijswijk.nl/verhuizen</dcterms:identifier>
<dcterms:title>Verhuizen binnen Rijswijk</dcterms:title><dcterms:language>nl</dcterms:language>
<overheid:authority>Rijswijk</overheid:authority></overheidproduct:owmskern>
<overheidproduct:scmeta><overheidproduct:productID>999</overheidproduct:productID></overheidproduct:scmeta>
</overheidproduct:meta></overheidproduct:scproduct></originalData></gzd></srw:recordData></srw:record>
</srw:records></srw:searchRetrieveResponse>"""

ROBOTS = {
    "www.denhaag.nl": "User-agent: *\nDisallow: /nl/wp-admin/\nDisallow: /*.pdf$\n",
    "www.government.nl": "User-Agent: *\n\nSitemap: https://www.government.nl/sitemap.xml\n",
    "zoekdienst.overheid.nl": "",
}


def handler(request: httpx.Request) -> httpx.Response:
    host, path = request.url.host, request.url.path
    if path == "/robots.txt":
        return httpx.Response(200, text=ROBOTS.get(host, ""))
    if host == "www.denhaag.nl" and path == "/en/wp-json/wp/v2/pages":
        assert request.url.params["_fields"]
        assert "COCO-NewcomerBot" in request.headers["User-Agent"]
        return httpx.Response(200, json=WP_PAGE, headers={"X-WP-TotalPages": "1"})
    if host == "www.government.nl" and path == "/sitemap.xml":
        return httpx.Response(200, text=SITEMAP_INDEX)
    if host == "www.government.nl" and path == "/sitemap-1.xml":
        return httpx.Response(200, text=SITEMAP_1)
    if host == "www.government.nl" and path.startswith("/themes/family-health-and-care"):
        return httpx.Response(200, text=GOV_HTML)
    if host == "zoekdienst.overheid.nl":
        return httpx.Response(200, content=SRU_XML)
    if host == "www.thehagueinternationalcentre.nl" and path == "/sitemap.xml":
        return httpx.Response(200, text=THIC_SITEMAP)
    if host == "www.thehagueinternationalcentre.nl" and path == "/relocating/registration-procedure/municipal-registration":
        return httpx.Response(200, text=THIC_HTML)
    if host == "ind.nl" and path == "/en/sitemap.xml":
        return httpx.Response(200, text=IND_SITEMAP)
    if host == "ind.nl" and path == "/en/residence-permits/work/highly-skilled-migrant":
        return httpx.Response(200, text=IND_HTML)
    if host in ("www.thehagueinternationalcentre.nl", "ind.nl"):
        raise AssertionError(f"filtered URL should not be fetched: {request.url}")
    return httpx.Response(404)


def run():
    orig_init = cd.PoliteClient.__init__

    def patched_init(self, contact, delay):
        orig_init(self, contact, 0)
        self.client = httpx.Client(headers={"User-Agent": self.user_agent},
                                   transport=httpx.MockTransport(handler))

    cd.PoliteClient.__init__ = patched_init
    cd.SC_KEYWORDS = ["verhuizen", "bsn"]  # keep the test small

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "data"
        assert cd.main(["--contact", "test@example.com", "--out", str(out)]) == 0

        docs = [json.loads(l) for l in (out / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
        chunks = [json.loads(l) for l in (out / "chunks.jsonl").read_text(encoding="utf-8").splitlines()]
        services = [json.loads(l) for l in (out / "services.jsonl").read_text(encoding="utf-8").splitlines()]
        tests = [json.loads(l) for l in (out / "testset.jsonl").read_text(encoding="utf-8").splitlines()]

        ids = {d["id"] for d in docs}
        assert "denhaag-en-101" in ids, ids
        assert "denhaag-en-102" not in ids, "cookie page should be skipped"
        assert "denhaag-en-103" not in ids, "short page should be skipped"
        dh = next(d for d in docs if d["id"] == "denhaag-en-101")
        assert dh["title"] == "Registering at an address & BSN"
        assert dh["modified"] == "2026-10-01"
        assert "## What to bring" in dh["text"] and "- Passport" in dh["text"]
        assert "alert" not in dh["text"] and "x.jpg" not in dh["text"]

        gov = [d for d in docs if d["source"] == "government.nl"]
        assert len(gov) == 1, gov
        assert gov[0]["title"] == "Do I need health insurance?", gov[0]["title"]
        assert gov[0]["modified"] == "2026-05-01"
        assert "Menu Home" not in gov[0]["text"] and "Footer links" not in gov[0]["text"]
        assert "a reason to live in the Netherlands, such as work" in gov[0]["text"], gov[0]["text"]
        assert "## Who needs it" in gov[0]["text"], gov[0]["text"]

        assert len(services) == 1, services
        s = services[0]
        assert s["id"] == "sc-18301" and s["online_request"] == "ja"
        assert s["authority"] == "'s-Gravenhage" and s["audience"] == ["particulier"]
        assert s["upl_uri"].endswith("UPL-naam_nog_niet_beschikbaar")

        # The Hague International Centre: only the English guide page, title suffix removed
        thic = [d for d in docs if d["source"] == "thehagueinternationalcentre.nl"]
        assert len(thic) == 1, thic
        assert thic[0]["title"] == "Municipal registration" and thic[0]["modified"] == "2026-06-02"
        assert thic[0]["id"].startswith("thic-") and "## When do I need to register?" in thic[0]["text"]

        # IND: only the English permit page; accordion headings, steps and fee table kept
        ind = [d for d in docs if d["source"] == "ind.nl"]
        assert len(ind) == 1, ind
        it = ind[0]["text"]
        assert ind[0]["title"] == "Highly skilled migrant", ind[0]["title"]
        assert "## 1. Check requirements" in it, it
        assert "## Residence permit work" in it, it
        assert "Highly skilled migrant | € 423,00" in it, it
        assert "Show details" not in it, it
        assert (out / "raw" / "ind").is_dir() and (out / "raw" / "thic").is_dir()

        dh_chunks = [c for c in chunks if c["doc_id"] == "denhaag-en-101"]
        assert len(dh_chunks) >= 2, dh_chunks
        assert all(c["text"].startswith("Registering at an address & BSN") for c in dh_chunks)
        assert any("What to bring" in c["text"] and "- Passport" in c["text"] for c in dh_chunks)
        assert any(c["section"] == "Appointment" for c in dh_chunks), [c["section"] for c in dh_chunks]

        assert len(tests) == 5 and tests[3]["should_refuse"] is True
        assert (out / "raw" / "denhaag_en" / "page_001.json").exists()
        readme = (out / "README.md").read_text(encoding="utf-8")
        assert "| documents.jsonl | 4 |" in readme, readme
        # every website listed with what it provides, its count in this run and where it lands
        for site in ("denhaag.nl", "government.nl", "thehagueinternationalcentre.nl", "ind.nl",
                     "zoekdienst.overheid.nl"):
            assert f"({site}) |" in readme, site
        assert "| 1 document | documents.jsonl, chunks.jsonl |" in readme, readme
        assert "| 1 service | services.jsonl (not in documents/chunks) |" in readme, readme
        assert "`source` = `ind.nl`" in readme and "`raw/thic/`" in readme, readme

        # robots.txt: PDF blocked on denhaag.nl
        http = cd.PoliteClient("t@example.com", 0)
        assert not http.allowed("https://www.denhaag.nl/nl/guide.pdf")
        assert http.allowed("https://www.denhaag.nl/en/registering/")

        print("\nSample document:\n", json.dumps(dh, ensure_ascii=False, indent=2)[:900])
        print("\nSample chunk:\n", json.dumps(dh_chunks[1], ensure_ascii=False, indent=2)[:700])
        print("\nALL TESTS PASSED")


if __name__ == "__main__":
    run()


# ---------------- fallback scenarios ----------------
DH_INDEX = """<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>https://www.denhaag.nl/en/page-sitemap.xml</loc></sitemap>
<sitemap><loc>https://www.denhaag.nl/en/post-sitemap.xml</loc></sitemap></sitemapindex>"""
DH_PAGES = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://www.denhaag.nl/en/registering/</loc><lastmod>2026-10-01T10:00:00+00:00</lastmod></url>
<url><loc>https://www.denhaag.nl/en/guide.pdf</loc></url></urlset>"""
DH_HTML = f"""<html><head><title>Registering at an address | Municipality of The Hague</title></head>
<body><nav>Menu</nav><main><h1>Registering at an address</h1><p>{LONG}</p><p>{LONG}</p></main></body></html>"""


def make_handler(mode):
    def h(request):
        host, path = request.url.host, request.url.path
        if host == "www.denhaag.nl" and path != "/robots.txt":
            if path.startswith("/en/wp-json"):
                return httpx.Response(403)
            if mode == "all_refused":
                return httpx.Response(403)
            if path == "/en/sitemap_index.xml":
                return httpx.Response(200, text=DH_INDEX)
            if path == "/en/page-sitemap.xml":
                return httpx.Response(200, text=DH_PAGES)
            if path == "/en/post-sitemap.xml":
                raise AssertionError("post sitemap should not be followed")
            if path == "/en/registering/":
                return httpx.Response(200, text=DH_HTML)
        return handler(request)
    return h


def run_mode(mode):
    orig_init = cd.PoliteClient.__init__.__wrapped__ if hasattr(cd.PoliteClient.__init__, "__wrapped__") else None
    def patched_init(self, contact, delay):
        self.delay = 0
        self.user_agent = f"COCO-NewcomerBot/0.1 (THUAS student project; contact: {contact})"
        self.client = httpx.Client(headers={"User-Agent": self.user_agent}, transport=httpx.MockTransport(make_handler(mode)))
        self._robots = {}
        self._last_request = 0.0
    cd.PoliteClient.__init__ = patched_init
    cd.SC_KEYWORDS = ["verhuizen"]
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "data"
        code = cd.main(["--contact", "t@example.com", "--out", str(out)])
        docs = [json.loads(l) for l in (out / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
        readme = (out / "README.md").read_text(encoding="utf-8")
        return code, docs, readme


code, docs, readme = run_mode("api_refused")
dh = [d for d in docs if d["source"] == "denhaag.nl"]
assert code == 0, readme
assert len(dh) == 1 and dh[0]["title"] == "Registering at an address", dh
assert dh[0]["modified"] == "2026-10-01" and "Menu" not in dh[0]["text"]
assert any(d["source"] == "government.nl" for d in docs)
print("\nFALLBACK (API refused -> sitemap) PASSED")

code, docs, readme = run_mode("all_refused")
assert code == 1
assert not any(d["source"] == "denhaag.nl" for d in docs)
assert any(d["source"] == "government.nl" for d in docs), "other sources must continue"
assert "Problems during collection" in readme and "refuses automated access" in readme, readme
print("ALL REFUSED -> reported, others continue PASSED")


# ---------------- server stops responding / --reuse-raw ----------------
IND_MANY = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://ind.nl/en/residence-permits/work/highly-skilled-migrant</loc><lastmod>2026-11-20</lastmod></url>
""" + "".join(f"<url><loc>https://ind.nl/en/residence-permits/work/page-{n}</loc></url>\n" for n in range(8)) + "</urlset>"


def ind_handler(ind_down: bool):
    def h(request):
        if request.url.host == "ind.nl":
            if request.url.path == "/en/sitemap.xml":
                return httpx.Response(200, text=IND_MANY)
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="")
            if ind_down or "page-" in request.url.path:
                raise httpx.ConnectTimeout("timed out", request=request)
        return handler(request)
    return h


def run_ind(out: Path, ind_down: bool, extra: list[str]):
    def patched_init(self, contact, delay):
        self.delay = 0
        self.user_agent = f"COCO-NewcomerBot/0.1 (THUAS student project; contact: {contact})"
        self.client = httpx.Client(headers={"User-Agent": self.user_agent},
                                   transport=httpx.MockTransport(ind_handler(ind_down)))
        self._robots = {}
        self._last_request = 0.0
    cd.PoliteClient.__init__ = patched_init
    code = cd.main(["--contact", "t@example.com", "--out", str(out), "--skip", "denhaag", *extra])
    docs = [json.loads(l) for l in (out / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    return code, docs, (out / "README.md").read_text(encoding="utf-8")


with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp) / "data"
    # 1st run: the highly-skilled-migrant page works, then IND times out on every page -> source stopped,
    # the page collected so far is kept, other sources continue.
    code, docs, readme = run_ind(out, ind_down=False, extra=[])
    assert code == 1, readme
    assert sum(d["source"] == "ind.nl" for d in docs) == 1, [d["url"] for d in docs]
    assert any(d["source"] == "thehagueinternationalcentre.nl" for d in docs)
    assert "IND: stopped after 5 failed requests in a row" in readme, readme
    assert "| 1 document (incomplete, see Problems) |" in readme, readme
    assert "| not in this version (skipped) |" in readme, readme  # denhaag skipped
    print("IND STOPS RESPONDING -> source stopped, partial result kept, others continue PASSED")

    # 2nd run with --reuse-raw while IND is completely down: the saved page is used, not re-fetched.
    code, docs, readme = run_ind(out, ind_down=True, extra=["--reuse-raw"])
    ind = [d for d in docs if d["source"] == "ind.nl"]
    assert len(ind) == 1 and "## 1. Check requirements" in ind[0]["text"], ind
    print("--reuse-raw uses saved pages PASSED")
