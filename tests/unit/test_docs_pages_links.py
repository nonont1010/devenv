"""docs/index.html must only use relative links that resolve on disk."""

from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"
INDEX = DOCS / "index.html"
_EXTERNAL = ("http://", "https://", "mailto:", "javascript:", "data:", "//")


def _local_refs(html: str) -> list[str]:
    refs = re.findall(r'(?:src|href)="([^"]+)"', html)
    return [r for r in refs if not r.startswith("#") and not r.startswith(_EXTERNAL)]


def test_index_exists_and_nojekyll() -> None:
    assert INDEX.is_file()
    assert (DOCS / ".nojekyll").is_file()


def test_relative_links_resolve() -> None:
    html = INDEX.read_text(encoding="utf-8")
    refs = _local_refs(html)
    assert refs, "expected relative links in docs/index.html"
    missing = []
    for ref in refs:
        assert not ref.startswith("/"), f"absolute path breaks project Pages: {ref}"
        path = ref.split("#", 1)[0].split("?", 1)[0]
        if not path or path.startswith("?"):
            continue  # query-only deep links like ?doc=purpose.md
        if "doc=" in path:
            continue
        if not (DOCS / path).resolve().exists():
            missing.append(ref)
    assert not missing, f"broken relative links in docs/index.html: {sorted(set(missing))}"


def test_required_metadata_and_data_attrs() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert 'rel="icon"' in html and 'href="assets/icon.svg"' in html
    assert re.search(r'property="og:image"\s+content="assets/logo\.png"', html)
    assert "prefers-reduced-motion" in html
    for ref in re.findall(r'data-zoom="([^"]+)"', html):
        assert (DOCS / ref).exists(), f"missing zoom asset: {ref}"


def test_markdown_viewer_and_download_controls() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert 'src="assets/js/md-viewer.js"' in html
    assert (DOCS / "assets/js/md-viewer.js").is_file()
    assert 'id="md-viewer"' in html
    assert 'id="md-download"' in html
    assert "download=" in html
    # Hub entries expose data-md paths that exist on disk
    paths = re.findall(r'data-md="([^"]+)"', html)
    assert paths
    for p in set(paths):
        assert (DOCS / p).is_file(), f"missing markdown for data-md={p}"


def test_no_personal_hostnames() -> None:
    html = INDEX.read_text(encoding="utf-8").lower()
    for bad in ("/home/", ".local\"", "192.168.", "10.0.0."):
        assert bad not in html
