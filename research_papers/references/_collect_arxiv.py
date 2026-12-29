"""Query the official open arXiv API for legal open-access research papers."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

NS = {"a": "http://www.w3.org/2005/Atom"}


def main() -> None:
    queries = [
        ("job_rec", 'all:"job recommendation" AND (all:skills OR all:NLP OR all:"deep learning")'),
        ("skill_ext", 'all:"skill extraction" AND all:job'),
        ("resume", 'all:"resume parsing" AND all:NLP'),
        ("unemp", 'all:"unemployment rate" AND (all:forecasting OR all:prediction) AND all:"machine learning"'),
        ("career", 'all:"career recommendation" AND all:skills'),
    ]
    out: dict[str, list[dict]] = {}
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for key, q in queries:
            try:
                r = client.get(
                    "https://export.arxiv.org/api/query",
                    params={"search_query": q, "start": 0, "max_results": 8, "sortBy": "relevance"},
                )
                r.raise_for_status()
                root = ET.fromstring(r.text)
                rows = []
                for e in root.findall("a:entry", NS):
                    aid = (e.find("a:id", NS).text or "").strip()  # type: ignore[union-attr]
                    pub = (e.find("a:published", NS).text or "")[:4]  # type: ignore[union-attr]
                    title = " ".join((e.find("a:title", NS).text or "").split())  # type: ignore[union-attr]
                    summary = " ".join((e.find("a:summary", NS).text or "").split())  # type: ignore[union-attr]
                    # Strip version suffix for clean PDF url
                    pdf_url = aid.replace("/abs/", "/pdf/")
                    if not pdf_url.endswith(".pdf"):
                        pdf_url += ".pdf"
                    doi_el = e.find("{http://arxiv.org/schemas/atom}doi")
                    jref_el = e.find("{http://arxiv.org/schemas/atom}journal_ref")
                    rows.append(
                        {
                            "title": title,
                            "authors": [a.find("a:name", NS).text for a in e.findall("a:author", NS)[:12]],  # type: ignore[union-attr]
                            "year": int(pub) if pub.isdigit() else 0,
                            "venue": jref_el.text.strip() if jref_el is not None and jref_el.text else "arXiv preprint",
                            "doi": f"https://doi.org/{doi_el.text.strip()}" if doi_el is not None and doi_el.text else "",
                            "landing_url": aid,
                            "pdf_url": pdf_url,
                            "abstract": summary,
                            "is_oa": True,
                        }
                    )
                out[key] = rows
                print(f"=== arXiv {key}: {len(rows)} ===")
                for x in rows[:5]:
                    print(f"  [{x['year']}] {x['title'][:78]} | {x['landing_url']}")
            except Exception as exc:
                print(f"=== arXiv {key}: ERR {exc} ===")

    dest = Path("research_papers/references/_arxiv_candidates.json")
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved arXiv candidates to {dest}")


if __name__ == "__main__":
    main()
