"""Core domain entity ORM models: occupations, industries, locations, skills."""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


class Industry(Base, TimestampMixin):
    __tablename__ = "industries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    taxonomy_system: Mapped[str] = mapped_column(String(40), nullable=False, default="ISIC")
    sector_group: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    taxonomy_mappings: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)

    occupations: Mapped[list[Occupation]] = relationship(back_populates="industry")


class Occupation(Base, TimestampMixin):
    __tablename__ = "occupations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    industry_id: Mapped[int | None] = mapped_column(
        ForeignKey("industries.id", ondelete="SET NULL"), index=True
    )
    taxonomy_system: Mapped[str] = mapped_column(String(40), nullable=False, default="ISCO-08")
    experience_level: Mapped[str] = mapped_column(String(40), nullable=False, default="mid")
    education_requirement: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    interest_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    core_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    taxonomy_mappings: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)

    industry: Mapped[Industry | None] = relationship(back_populates="occupations")
    aliases: Mapped[list[OccupationAlias]] = relationship(
        back_populates="occupation", cascade="all, delete-orphan"
    )


class OccupationAlias(Base, TimestampMixin):
    __tablename__ = "occupation_aliases"
    __table_args__ = (
        UniqueConstraint("alias", name="uq_occupation_aliases_alias"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occupation_id: Mapped[int] = mapped_column(
        ForeignKey("occupations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alias: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="internal")

    occupation: Mapped[Occupation] = relationship(back_populates="aliases")


class Location(Base, TimestampMixin):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint(
            "level IN ('global', 'country', 'state', 'region', 'city')",
            name="valid_location_level",
        ),
        Index("ix_locations_country_level", "country_code", "level"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    level: Mapped[str] = mapped_column(String(30), nullable=False, default="country")
    country_code: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    country_name: Mapped[str] = mapped_column(String(120), nullable=False)
    state_region: Mapped[str | None] = mapped_column(String(120))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"))
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()


class Skill(Base, TimestampMixin):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    subcategory: Mapped[str | None] = mapped_column(String(80))
    taxonomy_source: Mapped[str] = mapped_column(String(64), nullable=False, default="internal")
    description: Mapped[str | None] = mapped_column(Text)

    aliases: Mapped[list[SkillAlias]] = relationship(
        back_populates="skill", cascade="all, delete-orphan"
    )


class SkillAlias(Base, TimestampMixin):
    __tablename__ = "skill_aliases"
    __table_args__ = (
        UniqueConstraint("alias", name="uq_skill_aliases_alias"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alias: Mapped[str] = mapped_column(String(160), nullable=False, index=True)

    skill: Mapped[Skill] = relationship(back_populates="aliases")
