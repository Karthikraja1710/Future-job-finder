"""Fetch verified IEEE publications (member 263, DOI 10.1109/*) via the official CrossRef REST API."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

HEADERS = {"User-Agent": "FutureJobFinderAcademicReview/1.0 (mailto:research-review@example.com)"}


def strip_jats(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def query_crossref_ieee(q: str, rows: int = 8) -> list[dict]:
    params = {
        "query.bibliographic": q,
        "filter": "member:263,from-pub-date:2020-01-01,until-pub-date:2026-12-31",
        "rows": rows,
        "select": "DOI,title,author,published,container-title,abstract,URL,type,is-referenced-by-count",
    }
    r = httpx.get("https://api.crossref.org/works", params=params, headers=HEADERS, timeout=25)
    r.raise_for_status()
    items = []
    for w in r.json().get("message", {}).get("items", []):
        title = (w.get("title") or [""])[0].strip()
        if not title:
            continue
        authors = []
        for a in w.get("author", [])[:12]:
            name = f"{a.get('given', '')} {a.get('family', '')}".strip()
            if name:
                authors.append(name)
        year = 0
        for dk in ("published", "published-print", "published-online"):
            parts = (w.get(dk) or {}).get("date-parts", [[]])
            if parts and parts[0]:
                year = int(parts[0][0])
                break
        venue = (w.get("container-title") or [""])[0].strip()
        doi = w.get("DOI") or ""
        items.append(
            {
                "title": title,
                "authors": authors,
                "year": year,
                "venue": venue,
                "publisher": "IEEE",
                "doi": f"https://doi.org/{doi}" if doi else "",
                "cited_by_count": w.get("is-referenced-by-count", 0),
                "landing_url": w.get("URL") or (f"https://doi.org/{doi}" if doi else ""),
                "abstract": strip_jats(w.get("abstract")),
                "type": w.get("type", ""),
            }
        )
    return items


def main() -> None:
    queries = {
        "ieee_job_rec": "job recommendation system machine learning",
        "ieee_career": "career recommendation system skills NLP",
        "ieee_resume": "resume parsing NLP skill extraction job matching",
        "ieee_unemp": "unemployment rate prediction machine learning ARIMA XGBoost",
        "ieee_market": "job market trend prediction labor market analytics machine learning",
    }
    all_ieee: dict[str, list[dict]] = {}
    for k, q in queries.items():
        try:
            hits = query_crossref_ieee(q, rows=8)
            all_ieee[k] = hits
            print(f"=== CrossRef IEEE {k}: {len(hits)} ===")
            for h in hits[:5]:
                print(
                    f"  [{h['year']}] cites={h['cited_by_count']:2d} | {h['title'][:72]} | "
                    f"{h['venue'][:35]} | {h['doi']}"
                )
        except Exception as exc:
            print(f"=== CrossRef IEEE {k}: ERR {exc} ===")

    dest = Path("research_papers/references/_crossref_ieee.json")
    dest.write_text(json.dumps(all_ieee, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved IEEE candidates to {dest}")


if __name__ == "__main__":
    main()
