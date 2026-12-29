"""Initialize database schema (runs Alembic upgrade or create_all) and seed reference catalogs."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

import app.database.models  # noqa: F401
from app.config.settings import get_settings
from app.database.base import Base
from app.database.models import User
from app.database.session import engine, session_scope
from app.security.auth import hash_password
from data_pipeline.pipeline import seed_reference_catalogs


def main() -> None:
    settings = get_settings()
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    with session_scope() as db:
        counts = seed_reference_catalogs(db)
        print(f"Database initialized ({settings.database_url}). Catalogs added: {counts}")
        if settings.seed_admin and settings.admin_password:
            exists = db.scalar(select(User).where(User.email == settings.admin_email.lower()))
            if not exists:
                db.add(
                    User(
                        email=settings.admin_email.lower(),
                        full_name="System Administrator",
                        hashed_password=hash_password(settings.admin_password),
                        role="admin",
                        is_active=True,
                    )
                )
                print(f"Admin user seeded: {settings.admin_email}")


if __name__ == "__main__":
    main()
