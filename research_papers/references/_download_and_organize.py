"""Curate verified papers, download legal open-access PDFs, validate readability, and organize folders.

Strictly legal open-access downloads only. Never bypasses IEEE or publisher paywalls.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

ROOT = Path("research_papers")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; FutureJobFinderAcademicReview/1.0)",
    "Accept": "application/pdf,*/*",
}


def slugify(text: str, max_len: int = 58) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_")
    return clean[:max_len]


def is_valid_pdf(path: Path) -> tuple[bool, int]:
    if not path.exists():
        return False, 0
    size = path.stat().st_size
    if size < 15_000:
        return False, size
    with path.open("rb") as fh:
        head = fh.read(5)
    return head == b"%PDF-", size


def download_pdf(url: str, dest: Path) -> tuple[bool, str, int]:
    if not url or not url.startswith("http"):
        return False, "No open-access PDF URL available", 0
    # Never attempt to scrape gated IEEE Xplore / paywalled HTML pages
    if any(b in url.lower() for b in ("ieeexplore.ieee.org", "sciencedirect.com", "springer.com/chapter", "dl.acm.org/doi/10")):
        return False, "Publisher landing page (likely subscription-gated; no direct OA PDF)", 0
    try:
        with httpx.Client(timeout=35, follow_redirects=True, headers=HEADERS) as client:
            r = client.get(url)
            if r.status_code != 200:
                return False, f"HTTP {r.status_code}", 0
            ctype = (r.headers.get("content-type") or "").lower()
            data = r.content
            if not data.startswith(b"%PDF-") and "pdf" not in ctype:
                return False, f"Non-PDF response ({ctype[:40]})", 0
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            ok, size = is_valid_pdf(dest)
            if not ok:
                dest.unlink(missing_ok=True)
                return False, f"Invalid or tiny PDF ({size} bytes)", size
            return True, "Downloaded & verified (%PDF- header)", size
    except Exception as exc:
        if dest.exists():
            dest.unlink(missing_ok=True)
        return False, str(exc)[:120], 0


def find_by_substring(items: list[dict], substr: str) -> dict | None:
    s = substr.lower()
    for it in items:
        if s in (it.get("title") or "").lower():
            return it
    return None


def main() -> None:
    arxiv = json.loads((ROOT / "references" / "_arxiv_candidates.json").read_text(encoding="utf-8"))
    oa = json.loads((ROOT / "references" / "_openalex_candidates.json").read_text(encoding="utf-8"))
    ieee = json.loads((ROOT / "references" / "_crossref_ieee.json").read_text(encoding="utf-8"))

    flat_arxiv = [p for lst in arxiv.values() for p in lst]
    flat_oa = [p for lst in oa.values() for p in lst]
    flat_ieee = [p for lst in ieee.values() for p in lst]

    # Exact curated manifest: (category_folder, is_base, source_list, title_substring, fallback_pdf_url)
    specs = [
        # --- 5 BASE PAPERS (all legal open-access!) ---
        ("base_papers", True, flat_arxiv, "JobFormer: Skill-Aware Job Recommendation", None),
        ("base_papers", True, flat_arxiv, "Deep Learning-based Computational Job Market Analysis", None),
        ("base_papers", True, flat_oa, "From Data to Insight: Transforming Online Job Postings", "https://www.mdpi.com/2078-2489/15/8/496/pdf"),
        ("base_papers", True, flat_arxiv, "Unemployment Dynamics Forecasting", None),
        ("base_papers", True, flat_oa, "Unemployment Dynamics Forecasting", "https://arxiv.org/pdf/2505.01933.pdf"),
        ("base_papers", True, flat_arxiv, "An Integrated System for Real-Time Student Assessment and Career Guidance", None),
        # --- NLP / SKILL EXTRACTION & RESUME PARSING ---
        ("nlp_resume_parsing", False, flat_oa, "SkillSpan: Hard and Soft Skill Extraction", "https://aclanthology.org/2022.naacl-main.366.pdf"),
        ("nlp_resume_parsing", False, flat_oa, "SkiLLMo: Normalized ESCO Skill Extraction", None),
        ("nlp_resume_parsing", False, flat_arxiv, "Skill Extraction from Job Postings using Weak Supervision", None),
        ("nlp_resume_parsing", False, flat_arxiv, "Rethinking Skill Extraction in the Job Market Domain", None),
        ("nlp_resume_parsing", False, flat_arxiv, "Job Skill Extraction via LLM-Centric Multi-Module Framework", None),
        # --- JOB RECOMMENDATION ---
        ("job_recommendation", False, flat_oa, "Deep Job Understanding at LinkedIn", None),
        ("job_recommendation", False, flat_oa, "Cost-Effective and Interpretable Job Skill Recommendation", None),
        # --- UNEMPLOYMENT PREDICTION ---
        ("unemployment_prediction", False, flat_oa, "Forecasting of the Unemployment Rate in Turkey", "https://www.mdpi.com/2071-1050/16/15/6509/pdf"),
        ("unemployment_prediction", False, flat_arxiv, "Explainable Pooled Hybrid Forecasting of Unemployment", None),
        ("unemployment_prediction", False, flat_arxiv, "Conceptualizing predictive conceptual model for unemployment rates", None),
        # --- MACHINE LEARNING / LABOUR MARKET ---
        ("machine_learning", False, flat_oa, "Evaluation of Profession Predictions for Today and the Future", None),
        ("machine_learning", False, flat_oa, "CV Summary and Professional Recommendations Using RAG", None),
        # --- 8 VERIFIED IEEE PAPERS (2020-2026) ---
        ("ieee_papers", False, flat_ieee, "Job Recommendation System using Machine Learning", None),
        ("ieee_papers", False, flat_ieee, "Resume Parser and Job Recommendation System using Machine Learning", None),
        ("ieee_papers", False, flat_ieee, "Machine Learning based Ideal Job Role Fit and Career Recommendation", None),
        ("ieee_papers", False, flat_ieee, "ResML: An Improved Resume Screening and Job Recommendation System", None),
        ("ieee_papers", False, flat_ieee, "Job Recommendation System, Machine Learning, Regression, Classification", None),
        ("ieee_papers", False, flat_ieee, "Machine Learning-Driven Economic Modeling for Enhanced Unemployment Rate", None),
        ("ieee_papers", False, flat_ieee, "AI-Powered Personalized Career and Skill Recommendation Framework", None),
        ("ieee_papers", False, flat_ieee, "Dynamic and Personalized Career Path Prediction using Machine Learning", None),
    ]

    catalog: list[dict] = []
    seen_titles: set[str] = set()

    for folder, is_base, pool, substr, fallback_pdf in specs:
        match = find_by_substring(pool, substr)
        if not match:
            continue
        norm_title = re.sub(r"\W+", "", match["title"].lower())
        if norm_title in seen_titles:
            continue
        seen_titles.add(norm_title)

        year = match.get("year") or ""
        fname = f"{year}_{slugify(match['title'])}.pdf"
        dest_pdf = ROOT / folder / fname

        # Collect candidate legal open-access URLs
        pdf_candidates = []
        if fallback_pdf:
            pdf_candidates.append(fallback_pdf)
        if match.get("pdf_url"):
            pdf_candidates.append(match["pdf_url"])
        if match.get("oa_pdf_url"):
            pdf_candidates.append(match["oa_pdf_url"])

        downloaded = False
        dl_status = "No open-access PDF URL available (official link saved)"
        file_bytes = 0
        saved_rel = None

        for url in dict.fromkeys(pdf_candidates):
            ok, msg, sz = download_pdf(url, dest_pdf)
            if ok:
                downloaded = True
                dl_status = msg
                file_bytes = sz
                saved_rel = str(dest_pdf).replace("\\", "/")
                break
            dl_status = msg

        record = {
            "id": len(catalog) + 1,
            "folder": folder,
            "is_base_paper": is_base,
            "is_ieee": folder == "ieee_papers",
            "title": match["title"],
            "authors": match.get("authors", []),
            "year": match.get("year"),
            "venue": match.get("venue", ""),
            "publisher": match.get("publisher", ""),
            "doi": match.get("doi", ""),
            "official_url": match.get("doi") or match.get("landing_url") or "",
            "cited_by_count": match.get("cited_by_count", 0),
            "abstract": match.get("abstract", ""),
            "pdf_downloaded": downloaded,
            "pdf_path": saved_rel,
            "pdf_bytes": file_bytes,
            "download_status": dl_status,
        }
        catalog.append(record)

        # Write individual metadata/summary card for every paper (especially IEEE paywalled ones)
        card_path = ROOT / folder / f"{year}_{slugify(match['title'])}.md"
        authors_str = ", ".join(record["authors"]) if record["authors"] else "See official page"
        card_md = (
            f"# {record['title']}\n\n"
            f"- **Authors:** {authors_str}\n"
            f"- **Year:** {record['year']}\n"
            f"- **Venue:** {record['venue'] or 'See official record'}\n"
            f"- **Publisher:** {record['publisher'] or 'N/A'}\n"
            f"- **DOI:** {record['doi'] or 'N/A'}\n"
            f"- **Official URL:** {record['official_url'] or 'N/A'}\n"
            f"- **PDF Status:** {'Downloaded (' + str(round(file_bytes/1024, 1)) + ' KB)' if downloaded else 'Unavailable via open access — ' + dl_status}\n"
            f"- **Local PDF:** `{saved_rel}`\n" if downloaded else
            f"# {record['title']}\n\n"
            f"- **Authors:** {authors_str}\n"
            f"- **Year:** {record['year']}\n"
            f"- **Venue:** {record['venue'] or 'See official record'}\n"
            f"- **Publisher:** {record['publisher'] or 'N/A'}\n"
            f"- **DOI:** {record['doi'] or 'N/A'}\n"
            f"- **Official URL:** {record['official_url'] or 'N/A'}\n"
            f"- **PDF Status:** Unavailable via legal open access ({dl_status}). Full paper must be accessed via IEEE Xplore / institutional subscription.\n"
        )
        card_md += f"\n## Abstract\n\n{record['abstract'] or '_Abstract not supplied in public API metadata; view official URL above._'}\n"
        card_path.write_text(card_md, encoding="utf-8")

        status_icon = "PDF OK" if downloaded else "LINK ONLY"
        print(f"[{record['id']:2d}] {status_icon:9s} | {folder:23s} | {year} | {match['title'][:65]} ({file_bytes//1024} KB)")

    # Save master JSON catalog & BibTeX
    (ROOT / "references" / "papers_catalog.json").write_text(
        json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    bib_entries = []
    for r in catalog:
        first_author = (r["authors"][0].split()[-1] if r["authors"] else "Paper")
        key = re.sub(r"[^a-zA-Z0-9]", "", f"{first_author}{r['year']}{r['id']}")
        entry_type = "inproceedings" if "conference" in (r["venue"] or "").lower() or "symposium" in (r["venue"] or "").lower() else "article"
        venue_field = "booktitle" if entry_type == "inproceedings" else "journal"
        doi_clean = (r["doi"] or "").replace("https://doi.org/", "")
        bib_entries.append(
            f"@{entry_type}{{{key},\n"
            f"  title = {{{r['title']}}},\n"
            f"  author = {{{' and '.join(r['authors'])}}},\n"
            f"  year = {{{r['year']}}},\n"
            f"  {venue_field} = {{{r['venue'] or 'arXiv preprint'}}},\n"
            + (f"  doi = {{{doi_clean}}},\n" if doi_clean else "")
            + f"  url = {{{r['official_url']}}}\n"
            f"}}\n"
        )
    (ROOT / "references" / "references.bib").write_text("\n".join(bib_entries), encoding="utf-8")
    dl_count = sum(1 for r in catalog if r["pdf_downloaded"])
    print(f"\nTOTAL CURATED: {len(catalog)} papers | VERIFIED PDFs DOWNLOADED: {dl_count} | LINK/METADATA ONLY: {len(catalog) - dl_count}")


if __name__ == "__main__":
    main()
