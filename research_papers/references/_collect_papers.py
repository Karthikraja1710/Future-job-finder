"""Fetch verified academic paper metadata and legal open-access PDFs via OpenAlex & arXiv APIs.

Strictly open-access only: never bypasses paywalls or downloads unauthorized copies.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

ROOT = Path("research_papers")
HEADERS = {"User-Agent": "FutureJobFinderAcademicReview/1.0 (mailto:research-review@example.com)"}


def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos: dict[int, str] = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[k] for k in sorted(pos))


def query_openalex(q: str, per_page: int = 12, extra_filter: str = "") -> list[dict]:
    flt = "publication_year:2020-2026"
    if extra_filter:
        flt += "," + extra_filter
    params = {
        "search": q,
        "per-page": per_page,
        "filter": flt,
        "sort": "relevance_score:desc",
    }
    r = httpx.get("https://api.openalex.org/works", params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    out = []
    for w in r.json().get("results", []):
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        oa = w.get("open_access") or {}
        best_oa = w.get("best_oa_location") or {}
        doi = w.get("doi") or ""
        title = (w.get("title") or "").strip()
        if not title:
            continue
        out.append(
            {
                "id": w.get("id"),
                "title": title,
                "authors": [a["author"]["display_name"] for a in w.get("authorships", [])[:12]],
                "year": w.get("publication_year"),
                "venue": (src.get("display_name") or "").strip(),
                "publisher": (src.get("host_organization_name") or "").strip(),
                "doi": doi,
                "cited_by_count": w.get("cited_by_count", 0),
                "is_oa": bool(oa.get("is_oa", False)),
                "oa_status": oa.get("oa_status") or "",
                "oa_pdf_url": best_oa.get("pdf_url") or oa.get("oa_url"),
                "landing_url": loc.get("landing_page_url") or doi,
                "abstract": reconstruct_abstract(w.get("abstract_inverted_index")),
            }
        )
    return out


def slugify(text: str, max_len: int = 60) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_")
    return clean[:max_len]


def main() -> None:
    queries = {
        # IEEE-indexed queries (OpenAlex DOI prefix 10.1109 matches official IEEE Xplore publications)
        "ieee_job_rec": ("job recommendation machine learning", "doi:10.1109/*"),
        "ieee_career": ("career recommendation system skills", "doi:10.1109/*"),
        "ieee_unemp": ("unemployment rate prediction machine learning", "doi:10.1109/*"),
        "ieee_resume": ("resume parsing NLP job matching", "doi:10.1109/*"),
        "ieee_market": ("job market trend labour forecasting machine learning", "doi:10.1109/*"),
        # Open-access queries (arXiv / SpringerOpen / MDPI / DOAJ / PMC / IEEE Access)
        "oa_job_rec": ("job recommendation deep learning skills", "open_access.is_oa:true"),
        "oa_skill_nlp": ("skill extraction job postings NLP", "open_access.is_oa:true"),
        "oa_unemp": ("unemployment rate forecasting XGBoost ARIMA machine learning", "open_access.is_oa:true"),
        "oa_career": ("career recommendation system skill gap", "open_access.is_oa:true"),
        "oa_resume": ("resume parsing named entity recognition NLP", "open_access.is_oa:true"),
        "oa_labor_ml": ("labour market trend prediction machine learning", "open_access.is_oa:true"),
    }

    candidates: dict[str, list[dict]] = {}
    for key, (q, ef) in queries.items():
        try:
            # OpenAlex doesn't accept wildcard on doi; filter publisher after fetching if needed
            if ef == "doi:10.1109/*":
                items = query_openalex(q, per_page=25, extra_filter="type:article|proceedings-article")
                items = [
                    it for it in items
                    if "10.1109/" in (it.get("doi") or "")
                    or "ieee" in (it.get("publisher") or "").lower()
                    or "ieee" in (it.get("venue") or "").lower()
                ]
            else:
                items = query_openalex(q, per_page=15, extra_filter=ef)
            candidates[key] = items
            print(f"=== {key}: {len(items)} hits ===")
            for it in items[:6]:
                print(
                    f"  [{it['year']}] cites={it['cited_by_count']:3d} OA={str(it['is_oa']):5s} | "
                    f"{it['title'][:72]} | {it['venue'][:30]} | {it['doi']}"
                )
        except Exception as exc:
            print(f"=== {key}: ERR {exc} ===")

    out_path = ROOT / "references" / "_openalex_candidates.json"
    out_path.write_text(json.dumps(candidates, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved candidates to {out_path}")


if __name__ == "__main__":
    main()
