"""Export all ORM models so Alembic and SQLAlchemy metadata register every table."""

from app.database.models.chat import ChatMessage, ChatSession
from app.database.models.data_registry import (
    DataQualityReport,
    DatasetVersion,
    DataSource,
    IngestionRun,
)
from app.database.models.entities import (
    Industry,
    Location,
    Occupation,
    OccupationAlias,
    Skill,
    SkillAlias,
)
from app.database.models.ml_models import (
    Forecast,
    IndustryAnalysis,
    IndustryTurningPoint,
    ModelMetric,
    ModelRun,
)
from app.database.models.observations import (
    EmploymentObservation,
    JobPosting,
    JobPostingSkill,
    SkillObservation,
)
from app.database.models.recommendations import CareerRecommendation
from app.database.models.users import AuditLog, User, UserProfile

__all__ = [
    "AuditLog",
    "CareerRecommendation",
    "ChatMessage",
    "ChatSession",
    "DataQualityReport",
    "DataSource",
    "DatasetVersion",
    "EmploymentObservation",
    "Forecast",
    "Industry",
    "IndustryAnalysis",
    "IndustryTurningPoint",
    "IngestionRun",
    "JobPosting",
    "JobPostingSkill",
    "Location",
    "ModelMetric",
    "ModelRun",
    "Occupation",
    "OccupationAlias",
    "Skill",
    "SkillAlias",
    "SkillObservation",
    "User",
    "UserProfile",
]
