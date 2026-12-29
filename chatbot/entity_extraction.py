"""Entity extraction matching user text against canonical database entities."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Industry, Location, Occupation, Skill


def extract_entities(db: Session, question: str) -> dict[str, Any]:
    """Identify referenced occupations, industries, skills, and locations safely."""
    q = question.lower()
    occupations = [
        o for o in db.scalars(select(Occupation)).all()
        if o.title.lower() in q
        or any(tok in q for tok in o.title.lower().split("/") if len(tok.strip()) > 4)
    ]
    # Keyword shortcuts for common phrasing
    if not occupations:
        all_occs = db.scalars(select(Occupation)).all()
        keyword_map = {
            "software": "Software Engineer",
            "web dev": "Software Engineer",
            "data scien": "Data Scientist",
            "ai engineer": "AI / Machine Learning Engineer",
            "machine learning": "AI / Machine Learning Engineer",
            "devops": "Cloud & DevOps Engineer",
            "cloud": "Cloud & DevOps Engineer",
            "cyber": "Cybersecurity Analyst",
            "robot": "Robotics & Automation Engineer",
            "solar": "Renewable Energy Systems Engineer",
            "renewable": "Renewable Energy Systems Engineer",
            "supply chain": "Supply Chain & Logistics Analyst",
            "data entry": "Data Entry & Routine Operations Specialist",
            "bpo": "Data Entry & Routine Operations Specialist",
        }
        for kw, title in keyword_map.items():
            if kw in q:
                match = next((o for o in all_occs if o.title == title), None)
                if match and match not in occupations:
                    occupations.append(match)

    industries = [i for i in db.scalars(select(Industry)).all() if i.name.lower().split("&")[0].strip() in q]
    skills = [s for s in db.scalars(select(Skill)).all() if len(s.name) > 2 and s.name.lower() in q]
    locations = [
        loc for loc in db.scalars(select(Location)).all()
        if loc.name.lower() in q or (loc.code.lower() == "usa" and "us " in q + " ")
    ]
    return {
        "occupations": occupations[:3],
        "industries": industries[:3],
        "skills": skills[:5],
        "locations": locations[:4],
    }
