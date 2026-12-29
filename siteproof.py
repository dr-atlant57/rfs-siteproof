#!/usr/bin/env python3
"""Dependency-free static website publication audit."""
import argparse
import json
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

VERSION = "0.1.0"

@dataclass(frozen=True)
class Finding:
    level: str
    code: str
    page: str
    detail: str

class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = []
        self.in_title = False
        self.lang = ""
        self.description = []
        self.canonical = []
        self.alternates = []
        self.robots = []
        self.references = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if tag == "title":
            self.in_title = True
        if tag == "html":
            self.lang = a.get("lang", "").strip()
        if tag == "meta":
            name = a.get("name", "").lower()
            if name == "description":
                self.description.append(a.get("content", "").strip())
            if name == "robots":
                self.robots.append(a.get("content", "").lower())
        if tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel:
                self.canonical.append(a.get("href", ""))
            if "alternate" in rel and a.get("hreflang"):
                self.alternates.append((a["hreflang"].lower(), a.get("href", "")))
        if tag in {"a", "area", "link"} and a.get("href"):
            self.references.append(a["href"])
        if tag in {"img", "script", "iframe", "source", "audio", "video", "track", "embed"} and a.get("src"):
            self.references.append(a["src"])
        if tag == "video" and a.get("poster"):
            self.references.append(a["poster"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)

def page_url(page, origin):
    if page == "index.html":
        return origin + "/"
    if page.endswith("/index.html"):
        return origin + "/" + page[:-len("index.html")]
    return origin + "/" + page

def resolve(ref, base, origin, files):
    """Map same-origin references to actual published files, including directory indexes."""
    if not ref.strip():
        return None
    try:
        u = urlsplit(urljoin(base, ref.strip()))
        o = urlsplit(origin)
    except ValueError:
        return None
    if u.scheme not in {"http", "https"} or (u.scheme, u.netloc) != (o.scheme, o.netloc):
        return None
    decoded = unquote(u.path)
    if "\x00" in decoded or "\\" in decoded:
        return ("__invalid_path__", "")
    target = posixpath.normpath(decoded.lstrip("/"))
    if target in {"", "."}:
        target = "index.html"
    elif decoded.endswith("/"):
        target += "/index.html"
    elif target not in files and target + "/index.html" in files:
        target += "/index.html"
    return (target, unquote(u.fragment))

def audit(root, origin):
    root = Path(root).resolve()
    origin = origin.rstrip("/")
    parsed_origin = urlsplit(origin)
    if parsed_origin.scheme not in {"http", "https"} or not parsed_origin.netloc or parsed_origin.path or parsed_origin.query or parsed_origin.fragment:
        raise ValueError("origin must be an HTTP(S) origin, e.g. https://example.org")
    if not root.is_dir():
        raise ValueError("site root must be an existing directory")
    findings = []
    def add(level, code, page, detail):
        findings.append(Finding(level, code, page, detail))
    files = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and not p.is_symlink()
        and not any(part.startswith(".") or part == "node_modules" for part in p.relative_to(root).parts)
        and root in p.resolve().parents
    }
    docs = {}
    for page in sorted(p for p in files if p.lower().endswith((".html", ".htm"))):
        try:
            doc = Document()
            doc.feed((root / page).read_text(encoding="utf-8"))
            doc.close()
            docs[page] = doc
        except (OSError, UnicodeError) as exc:
            add("error", "unreadable_html", page, str(exc))
    if not docs:
        add("error", "no_html", ".", "No readable HTML documents found")
    titles = {}
    for page, doc in docs.items():
        base = page_url(page, origin)
        title = "".join(doc.title).strip()
        if not title:
            add("error", "no_title", page, "Missing title")
        else:
            titles.setdefault(" ".join(title.lower().split()), []).append(page)
        if not doc.lang:
            add("warning", "no_language", page, "Missing html lang")
        if not any(doc.description):
            add("warning", "no_description", page, "Missing meta description")
        if len(doc.description) > 1:
            add("warning", "duplicate_description", page, "Multiple meta descriptions")
        if len(doc.canonical) != 1:
            add("warning", "canonical_count", page, "Expected one canonical URL")
        for canonical in doc.canonical:
            cr = resolve(canonical, base, origin, files)
            if not canonical or cr is None:
                add("warning", "canonical_external_or_empty", page, canonical or "(empty)")
            elif cr[0] != page:
                add("warning", "canonical_mismatch", page, f"{canonical} maps to {cr[0]}")
        for ref in sorted(set(doc.references)):
            target = resolve(ref, base, origin, files)
            if target is None:
                continue
            filename, fragment = target
            if filename not in files:
                add("error", "missing_target", page, f"{ref} -> {filename}")
            elif fragment and filename in docs and not fragment.startswith(":~:text=") and fragment not in docs[filename].ids:
                add("warning", "missing_anchor", page, f"{ref} -> #{fragment}")
        locales = Counter(lang for lang, _ in doc.alternates)
        for lang, n in sorted(locales.items()):
            if n > 1:
                add("warning", "duplicate_hreflang", page, lang)
        for lang, ref in doc.alternates:
            target = resolve(ref, base, origin, files)
            if target is None or target[0] not in docs:
                add("warning", "unverified_hreflang", page, f"{lang}: {ref}")
                continue
            other = docs[target[0]]
            if lang != "x-default" and other.lang and other.lang.lower().split("-")[0] != lang.split("-")[0]:
                add("warning", "hreflang_language_mismatch", page, f"{lang}: {target[0]} has {other.lang}")
            if target[0] != page and not any(
                (resolved := resolve(r, page_url(target[0], origin), origin, files)) and resolved[0] == page
                for _, r in other.alternates
            ):
                add("warning", "hreflang_no_return", page, f"No return link from {target[0]}")
    for same_title_pages in titles.values():
        if len(same_title_pages) > 1:
            for page in same_title_pages:
                add("warning", "duplicate_title", page, "Also: " + ", ".join(p for p in same_title_pages if p != page))
    if "sitemap.xml" in files:
        try:
            tree = ET.parse(root / "sitemap.xml")
            tag = tree.getroot().tag.rsplit("}", 1)[-1]
            if tag != "urlset":
                add("warning", "sitemap_unsupported", "sitemap.xml", "Only a standard urlset is checked; sitemap indexes are not expanded")
            else:
                locs = [(x.text or "").strip() for x in tree.getroot().iter() if x.tag.rsplit("}", 1)[-1] == "loc"]
                for url, count in sorted(Counter(locs).items()):
                    if count > 1:
                        add("error", "sitemap_duplicate", "sitemap.xml", url)
                    target = resolve(url, origin + "/", origin, files)
                    if not url or target is None or target[0] not in files:
                        add("error", "sitemap_unresolved", "sitemap.xml", url or "(empty)")
                    elif target[0] in docs and any("noindex" in re.split(r"[,\s]+", r) for r in docs[target[0]].robots):
                        add("error", "sitemap_noindex", "sitemap.xml", url)
        except (ET.ParseError, OSError) as exc:
            add("error", "sitemap_invalid", "sitemap.xml", str(exc))
    else:
        add("warning", "no_sitemap", ".", "No sitemap.xml")
    findings.sort(key=lambda f: (f.level, f.page, f.code, f.detail))
    counts = Counter(f.level for f in findings)
    return {"version": VERSION, "origin": origin, "html_pages": len(docs),
            "errors": counts["error"], "warnings": counts["warning"],
            "findings": [asdict(f) for f in findings]}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", help="Directory containing static HTML output")
    parser.add_argument("--origin", required=True, help="Canonical website origin")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    parser.add_argument("--strict", action="store_true", help="Fail the process on warnings too")
    args = parser.parse_args(argv)
    try:
        report = audit(args.root, args.origin)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"SiteProof {VERSION}: {report['html_pages']} pages, {report['errors']} errors, {report['warnings']} warnings")
        for f in report["findings"]:
            print(f"{f['level'].upper():7} {f['code']:28} {f['page']}: {f['detail']}")
    return 1 if report["errors"] or (args.strict and report["warnings"]) else 0

if __name__ == "__main__":
    sys.exit(main())
