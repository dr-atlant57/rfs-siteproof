import tempfile
import contextlib
import io
import unittest
from pathlib import Path
from siteproof import audit, main, resolve

ORIGIN = "https://example.test"

class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def put(self, name, body):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    def page(self, name, url, title="Home", extra="", body="", lang="en"):
        self.put(name, f'<html lang="{lang}"><head><title>{title}</title><meta name="description" content="A public page"><link rel="canonical" href="{ORIGIN}{url}">{extra}</head><body>{body}</body></html>')
    def sitemap(self, *urls):
        self.put("sitemap.xml", '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{ORIGIN}{u}</loc></url>" for u in urls) + "</urlset>")
    def codes(self):
        return {f["code"] for f in audit(self.root, ORIGIN)["findings"]}
    def test_clean_link_and_anchor(self):
        self.page("index.html", "/", body='<a href="docs/#start">Docs</a>')
        self.page("docs/index.html", "/docs/", "Docs", body='<h1 id="start">Start</h1>')
        self.sitemap("/", "/docs/")
        result = audit(self.root, ORIGIN)
        self.assertEqual((result["html_pages"], result["errors"], result["warnings"]), (2, 0, 0))
    def test_missing_local_resource(self):
        self.page("index.html", "/", body='<img src="/missing.png"><a href="https://other.test/no">External</a>')
        self.sitemap("/")
        self.assertIn("missing_target", self.codes())
    def test_missing_fragment(self):
        self.page("index.html", "/", body='<a href="#not-here">Jump</a>')
        self.sitemap("/")
        self.assertIn("missing_anchor", self.codes())
    def test_reciprocal_hreflang(self):
        self.page("index.html", "/", extra='<link rel="alternate" hreflang="ru" href="/ru/">')
        self.page("ru/index.html", "/ru/", "Home RU", lang="ru", extra='<link rel="alternate" hreflang="en" href="/">')
        self.sitemap("/", "/ru/")
        self.assertNotIn("hreflang_no_return", self.codes())
    def test_missing_reciprocal(self):
        self.page("index.html", "/", extra='<link rel="alternate" hreflang="ru" href="/ru/">')
        self.page("ru/index.html", "/ru/", "Home RU", lang="ru")
        self.sitemap("/", "/ru/")
        self.assertIn("hreflang_no_return", self.codes())
    def test_sitemap_duplicate_and_noindex(self):
        self.page("index.html", "/", extra='<meta name="robots" content="noindex, follow">')
        self.sitemap("/", "/", "/gone/")
        self.assertTrue({"sitemap_duplicate", "sitemap_noindex", "sitemap_unresolved"} <= self.codes())
    def test_canonical_mismatch_and_duplicate_title(self):
        self.page("index.html", "/")
        self.page("second.html", "/")
        self.sitemap("/", "/second.html")
        self.assertTrue({"canonical_mismatch", "duplicate_title"} <= self.codes())
    def test_no_html(self):
        self.assertIn("no_html", self.codes())
    def test_resolve_query_encoded_path(self):
        files = {"a b/index.html"}
        self.assertEqual(resolve("/a%20b/?x=1#top", ORIGIN + "/", ORIGIN, files), ("a b/index.html", "top"))
        self.assertIsNone(resolve("mailto:hello@example.org", ORIGIN + "/", ORIGIN, files))
    def test_cli_exit_status(self):
        self.page("index.html", "/")
        self.sitemap("/")
        self.assertEqual(main([str(self.root), "--origin", ORIGIN]), 0)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main([str(self.root), "--origin", ORIGIN + "/bad"])
        self.assertEqual(exc.exception.code, 2)
        self.put("index.html", '<html><head><title>Hi</title></head></html>')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.root), "--origin", ORIGIN]), 0)
            self.assertEqual(main([str(self.root), "--origin", ORIGIN, "--strict"]), 1)

if __name__ == "__main__":
    unittest.main()
