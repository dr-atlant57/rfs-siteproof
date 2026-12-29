# RFS SiteProof

A small, dependency-free publication QA tool for multilingual static websites.
SiteProof checks a local build before release; it does not contact the internet,
send data, or modify website files.

## Why this exists

ROOT FRONTIER SYSTEMS maintains a portfolio of multilingual digital prototypes
and websites. Its public [frontier-systems repository](https://github.com/dr-atlant57/frontier-systems)
contains prior publication-audit scripts and CI workflows, including
[publication QA](https://github.com/dr-atlant57/frontier-systems/blob/main/.github/workflows/publication-qa.yml).
SiteProof extracts that general problem into a standalone reusable open-source
tool, without distributing the RFS business architecture or internal data.

This is an initial v0.1.0 release. External adoption and usage have not yet been
established. Contributions and real-world feedback are welcome.

## Quick start

Requires Python 3.10 or later; no third-party packages are needed.

```sh
python3 siteproof.py ./public --origin https://example.org
python3 siteproof.py ./public --origin https://example.org --json
python3 siteproof.py ./public --origin https://example.org --strict
```

Exit status is 0 for a clean audit (warnings allowed by default), 1 for
publication errors or warnings in strict mode, and 2 for invalid CLI usage.

### Checks

- Missing local page and asset targets; broken HTML anchor references.
- Page titles, unique titles, language and description metadata.
- Canonical URL count and local target consistency.
- Duplicate language annotations, target-language mismatches and return links.
- Sitemap URL resolution, duplicates, and noindex conflicts.

The JSON output lists findings with stable codes, severity, relative page paths,
and details. Integrate it into any CI pipeline after static-site generation.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

The included tests exercise valid and broken pages, language annotations,
sitemaps, redirects in canonical declarations, URL normalization and CLI exit
codes.

## Scope and limitations

A deliberately local, static check, not a web crawler or a replacement for
browser-based testing, accessibility audits, search indexing diagnostics,
security reviews or legal compliance. External URLs, JavaScript-generated
navigation, CSS URL references, srcset candidates, base-element semantics,
sitemap indexes and dynamic routing are outside v0.1 scope. Non-self canonicals
may be intentional; review warnings in context. The tool does not measure
search demand, user engagement, or commercial ROI.

## Roadmap

- Add configurable check severity and exclusions.
- Support sitemap indexes and richer resource discovery.
- Add multilingual fixtures and standard CI output formats.
- Add a separate optional browser smoke-test layer.

## License

MIT. The license applies to the contents of this standalone repository, not to
other RFS projects, trademarks, private data or methodologies.
