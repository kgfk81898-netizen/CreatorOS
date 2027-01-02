from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from creatoros.models import Base

def utcnow():
    return datetime.now(timezone.utc)

class WorkspaceRevision(Base):
    """Immutable, project-scoped snapshots of a long-running cinema workspace."""
    __tablename__ = "workspace_revisions"
    __table_args__ = (
        UniqueConstraint("project_id", "revision", name="uq_workspace_project_revision"),
        Index("ix_workspace_project_created", "project_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str] = mapped_column(String(240), default="Autosave")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
