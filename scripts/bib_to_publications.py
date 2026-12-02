"""Render mybib.bib into Jekyll _pages/publications.md and _data/featured_publications.yml.

Single source of truth: mybib.bib at the repo root. Re-run idempotently.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import OrderedDict
from pathlib import Path
from typing import Iterable

import bibtexparser
from bibtexparser.bparser import BibTexParser

AUTHOR_NAME = "Luyao Niu"  # The owner's name, to bold in author lists.

_TYPE_MAP = {
    "article": "Journal",
    "inproceedings": "Conference",
    "conference": "Conference",
    "incollection": "Conference",
    "misc": "Preprint",
    "unpublished": "Preprint",
    "techreport": "Preprint",
}

# Research topics for the filter buttons, in display order. Entries pick theirs
# with a comma-separated `topics` field in mybib.bib.
TOPICS = OrderedDict([
    ("llm-safety", "LLM Safety"),
    ("llm-training", "LLM Training & Reasoning"),
    ("agents", "Agents & Benchmarks"),
    ("ml-security", "Machine Learning Security"),
    ("control", "Safe Control & Robotics"),
    ("cps", "Cyber-Physical & Power Systems"),
    ("games", "Games & Learning Theory"),
])


def parse_bib(path: Path) -> list[dict]:
    """Parse a .bib file into a list of entry dicts."""
    parser = BibTexParser(common_strings=True)
    parser.ignore_nonstandard_types = False
    with open(path, encoding="utf-8") as f:
        db = bibtexparser.load(f, parser=parser)
    return db.entries


def _entry_type_label(entry: dict) -> str:
    return _TYPE_MAP.get(entry.get("ENTRYTYPE", "misc").lower(), "Preprint")


def _entry_year(entry: dict) -> int:
    raw = entry.get("year", "0").strip()
    try:
        return int(re.search(r"\d{4}", raw).group(0))
    except (AttributeError, ValueError):
        return 0


def group_by_year_and_type(entries: Iterable[dict]) -> "OrderedDict[int, OrderedDict[str, list[dict]]]":
    """Group entries by year (desc) then by type (Journal, Conference, Preprint)."""
    type_order = ["Journal", "Conference", "Preprint"]
    bucket: dict[int, dict[str, list[dict]]] = {}
    for e in entries:
        y = _entry_year(e)
        t = _entry_type_label(e)
        bucket.setdefault(y, {}).setdefault(t, []).append(e)
    out: "OrderedDict[int, OrderedDict[str, list[dict]]]" = OrderedDict()
    for year in sorted(bucket.keys(), reverse=True):
        out[year] = OrderedDict(
            (t, bucket[year][t]) for t in type_order if t in bucket[year]
        )
    return out


_EQUAL_MARKER = re.compile(r"\$\^\{?\*\}?\$|\*")


def _split_marker(raw: str) -> tuple[str, bool]:
    """Strip an inline equal-contribution marker ($^*$ or *) from an author name."""
    cleaned, n = _EQUAL_MARKER.subn("", raw)
    return cleaned, n > 0


def clean_title(raw: str) -> str:
    """Remove BibTeX case-protection braces and collapse whitespace."""
    return " ".join(raw.replace("{", "").replace("}", "").split())


def has_equal_contrib(entry: dict) -> bool:
    """True if the entry is flagged equal_contrib or any author carries an inline marker."""
    if _flag(entry, "equal_contrib"):
        return True
    return any(_split_marker(a)[1] for a in entry.get("author", "").split(" and "))


def _normalize_name(raw: str) -> str:
    """Convert 'Last, First' to 'First Last'. Leave 'First Last' untouched."""
    raw = " ".join(raw.split())
    if "," in raw:
        last, first = (p.strip() for p in raw.split(",", 1))
        return f"{first} {last}"
    return raw


def render_authors(authors_field: str, equal_contrib: bool = False) -> str:
    """Render the BibTeX `author` field as a comma-separated list with the
    owner's name bolded. Authors with an inline marker ($^*$ or *) get `\\*`;
    if equal_contrib, the first two authors get it as well."""
    target = AUTHOR_NAME.strip()
    rendered: list[str] = []
    for raw in authors_field.split(" and "):
        name, marked = _split_marker(raw)
        name = _normalize_name(name)
        if name.lower() == "others":
            rendered.append("et al.")
            continue
        out = f"**{name}**" if name == target else name
        rendered.append(out + ("\\*" if marked else ""))
    if equal_contrib and len(rendered) >= 2 and not any(r.endswith("\\*") for r in rendered):
        rendered[0] = rendered[0] + "\\*"
        rendered[1] = rendered[1] + "\\*"
    return ", ".join(rendered)


def render_links(entry: dict) -> str:
    """Render link badges from known fields. Returns a string of `[label](url)` separated by ` · `."""
    links: list[str] = []
    if doi := entry.get("doi"):
        links.append(f"[DOI](https://doi.org/{doi.strip()})")
    if url := entry.get("url"):
        label = "arXiv" if "arxiv.org" in url.lower() else "Paper"
        links.append(f"[{label}]({url.strip()})")
    if arxiv_id := entry.get("arxiv"):
        links.append(f"[arXiv](https://arxiv.org/abs/{arxiv_id.strip()})")
    if pdf := entry.get("pdf"):
        links.append(f"[PDF]({pdf.strip()})")
    if code := entry.get("code"):
        links.append(f"[Code]({code.strip()})")
    if project := entry.get("project"):
        links.append(f"[Project]({project.strip()})")
    return " · ".join(links)


def _venue(entry: dict) -> str:
    return clean_title(entry.get("journal") or entry.get("booktitle") or entry.get("howpublished") or "")


def _flag(entry: dict, key: str) -> bool:
    return str(entry.get(key, "")).strip().lower() == "true"


def entry_topics(entry: dict) -> list[str]:
    """Return the entry's topic ids, rejecting any id that is not in TOPICS."""
    topics = [t.strip() for t in entry.get("topics", "").split(",") if t.strip()]
    unknown = [t for t in topics if t not in TOPICS]
    if unknown:
        raise ValueError(f"{entry.get('ID', '?')}: unknown topics {', '.join(unknown)}")
    return topics


def render_filter_bar(entries: list[dict]) -> list[str]:
    """Render filter buttons for the topics in use, or nothing if no entry has topics."""
    used = [t for e in entries for t in entry_topics(e)]
    if not used:
        return []
    buttons = [f'<button type="button" data-topic="all" aria-pressed="true">All <span>{len(entries)}</span></button>']
    for topic, label in TOPICS.items():
        if count := used.count(topic):
            text = label.replace("&", "&amp;")
            buttons.append(
                f'<button type="button" data-topic="{topic}" aria-pressed="false">{text} <span>{count}</span></button>'
            )
    return [
        '<div class="pub-filters" role="group" aria-label="Filter papers by topic" hidden>',
        *buttons,
        "</div>",
        '<script defer src="/assets/js/pub-filter.js"></script>',
        "",
    ]


def render_publication(entry: dict) -> list[str]:
    """Render one paper as a list item: title, authors, venue, links."""
    topics = " ".join(entry_topics(entry))
    attrs = f'{{: data-topics="{topics}"}} ' if topics else ""
    authors = render_authors(entry.get("author", ""), equal_contrib=_flag(entry, "equal_contrib"))
    venue, year = _venue(entry), entry.get("year", "").strip()
    detail = f"*{venue}*, {year}." if venue else f"{year}."
    if note := " ".join(entry.get("note", "").split()):
        detail += f" **{note.rstrip('.')}.**"
    if links := render_links(entry):
        detail += f"<br>{links}"
    return [f"- {attrs}**{clean_title(entry.get('title', ''))}**<br>{authors}<br>{detail}"]


def render_publications_markdown(entries: list[dict]) -> str:
    """Render a Jekyll page grouping entries by year/type."""
    grouped = group_by_year_and_type(entries)
    any_equal = any(has_equal_contrib(e) for e in entries)

    lines: list[str] = []
    lines.append("---")
    lines.append('permalink: /publications/')
    lines.append('title: "Publications"')
    lines.append("author_profile: true")
    lines.append("redirect_from:")
    lines.append("  - /publications.html")
    lines.append("---")
    lines.append("")
    lines.append("<!-- AUTO-GENERATED by scripts/bib_to_publications.py. Edit mybib.bib, not this file. -->")
    lines.append("")
    lines.extend(render_filter_bar(entries))
    if any_equal:
        lines.append("\\* indicates equal contribution")
        lines.append("")

    for year, types in grouped.items():
        lines.append(f"## {year}")
        lines.append("")
        for type_label, type_entries in types.items():
            lines.append(f"### {type_label}")
            lines.append("")
            for e in type_entries:
                lines.extend(render_publication(e))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_featured_yaml(entries: list[dict]) -> str:
    """Render featured publications as a YAML list for the home page."""
    featured = sorted((e for e in entries if _flag(e, "featured")), key=_entry_year, reverse=True)
    lines = ["# AUTO-GENERATED by scripts/bib_to_publications.py. Edit mybib.bib, not this file."]
    for e in featured:
        fields = {
            "title": clean_title(e.get("title", "")),
            "authors": render_authors(e.get("author", ""), equal_contrib=_flag(e, "equal_contrib")),
            "venue": _venue(e),
            "year": e.get("year", "").strip(),
            "summary": " ".join(e.get("summary", "").split()),
            "links": render_links(e),
        }
        # JSON strings are valid YAML and escape quotes and backslashes safely.
        pairs = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items()]
        lines.append("- " + "\n  ".join(pairs))
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bib", default="mybib.bib", help="Path to .bib file")
    ap.add_argument("--out-publications", default="_pages/publications.md")
    ap.add_argument("--out-featured", default="_data/featured_publications.yml")
    args = ap.parse_args()

    entries = parse_bib(Path(args.bib))
    Path(args.out_publications).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_featured).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_publications).write_text(render_publications_markdown(entries), encoding="utf-8")
    Path(args.out_featured).write_text(render_featured_yaml(entries), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
