"""Observation, job posting, and skill demand ORM models."""

from __future__ import annotations

from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class EmploymentObservation(Base, TimestampMixin):
    __tablename__ = "employment_observations"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "occupation_id",
            "industry_id",
            "location_id",
            "observation_period",
            "measurement_type",
            "granularity",
            name="uq_emp_obs_natural_key",
        ),
        Index(
            "ix_emp_obs_lookup",
            "occupation_id",
            "location_id",
            "measurement_type",
            "observation_period",
        ),
        Index(
            "ix_emp_obs_industry_period",
            "industry_id",
            "measurement_type",
            "observation_period",
        ),
        CheckConstraint(
            "granularity IN ('monthly', 'quarterly', 'annual')",
            name="valid_obs_granularity",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occupation_id: Mapped[int | None] = mapped_column(
        ForeignKey("occupations.id", ondelete="SET NULL"), index=True
    )
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="SET NULL"), index=True
    )
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    observation_period: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    granularity: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")
    measurement_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    measurement_value: Mapped[float] = mapped_column(Float, nullable=False)
    measurement_unit: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), index=True
    )
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class JobPosting(Base, TimestampMixin):
    __tablename__ = "job_postings"
    __table_args__ = (
        UniqueConstraint("external_id", "source_id", name="uq_job_posting_external_source"),
        Index("ix_job_postings_occ_date", "occupation_id", "posted_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(120), nullable=False)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), index=True
    )
    occupation_id: Mapped[int | None] = mapped_column(
        ForeignKey("occupations.id", ondelete="SET NULL"), index=True
    )
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="SET NULL"), index=True
    )
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    title_raw: Mapped[str] = mapped_column(String(240), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    experience_level: Mapped[str | None] = mapped_column(String(60))
    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(10))
    posted_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class JobPostingSkill(Base, TimestampMixin):
    __tablename__ = "job_posting_skills"
    __table_args__ = (
        UniqueConstraint("job_posting_id", "skill_id", name="uq_posting_skill"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_posting_id: Mapped[int] = mapped_column(
        ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )
    extraction_method: Mapped[str] = mapped_column(String(40), nullable=False, default="dictionary")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)


class SkillObservation(Base, TimestampMixin):
    __tablename__ = "skill_observations"
    __table_args__ = (
        UniqueConstraint(
            "skill_id",
            "occupation_id",
            "industry_id",
            "location_id",
            "observation_period",
            "source_id",
            name="uq_skill_obs_natural_key",
        ),
        Index("ix_skill_obs_skill_period", "skill_id", "observation_period"),
        CheckConstraint("demand_share >= 0.0 AND demand_share <= 1.0", name="valid_demand_share"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )
    occupation_id: Mapped[int | None] = mapped_column(
        ForeignKey("occupations.id", ondelete="SET NULL"), index=True
    )
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="SET NULL"), index=True
    )
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), index=True
    )
    observation_period: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    posting_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_postings: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    demand_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="SET NULL"), index=True
    )
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
