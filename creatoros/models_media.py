from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from creatoros.models import Base

def utcnow():
    return datetime.now(timezone.utc)

class Scene(Base):
    __tablename__ = "scenes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(240))
    synopsis: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(240), default="")
    time_of_day: Mapped[str] = mapped_column(String(80), default="")
    target_seconds: Mapped[int] = mapped_column(Integer, default=120)
    shots: Mapped[list["Shot"]] = relationship(back_populates="scene", cascade="all, delete-orphan")

class Shot(Base):
    __tablename__ = "shots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scene_id: Mapped[str] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=6)
    camera: Mapped[str] = mapped_column(String(240), default="")
    shot_type: Mapped[str] = mapped_column(String(40), default="master")
    framing: Mapped[str] = mapped_column(String(80), default="")
    camera_angle: Mapped[str] = mapped_column(String(80), default="")
    camera_movement: Mapped[str] = mapped_column(String(120), default="")
    lens_mm: Mapped[float | None] = mapped_column(nullable=True)
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="16:9")
    frame_rate: Mapped[int] = mapped_column(Integer, default=24)
    subject_blocking: Mapped[str] = mapped_column(Text, default="")
    action_beats: Mapped[list] = mapped_column(JSON, default=list)
    dialogue: Mapped[str] = mapped_column(Text, default="")
    sound_design: Mapped[str] = mapped_column(Text, default="")
    lighting_notes: Mapped[str] = mapped_column(Text, default="")
    start_frame_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    end_frame_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    keyframe_uris: Mapped[list] = mapped_column(JSON, default=list)
    keyframe_indexes: Mapped[list] = mapped_column(JSON, default=list)
    transition_in: Mapped[str] = mapped_column(String(80), default="cut")
    transition_out: Mapped[str] = mapped_column(String(80), default="cut")
    edit_notes: Mapped[str] = mapped_column(Text, default="")
    visual_prompt: Mapped[str] = mapped_column(Text, default="")
    continuity_notes: Mapped[str] = mapped_column(Text, default="")
    character_ids: Mapped[list] = mapped_column(JSON, default=list)
    reference_asset_ids: Mapped[list] = mapped_column(JSON, default=list)
    location_id: Mapped[str | None] = mapped_column(ForeignKey("locations.id", ondelete="SET NULL"), nullable=True)
    prop_ids: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="planned")
    asset_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_job_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    provider_status_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_response_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    provider_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    generation_approved: Mapped[bool] = mapped_column(default=False)
    estimated_cost_usd: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    scene: Mapped[Scene] = relationship(back_populates="shots")


class Character(Base):
    __tablename__ = "characters"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    canonical_appearance: Mapped[str] = mapped_column(Text, default="")
    wardrobe_rules: Mapped[str] = mapped_column(Text, default="")
    voice_profile: Mapped[str] = mapped_column(Text, default="")
    negative_constraints: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class ReferenceAsset(Base):
    __tablename__ = "reference_assets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    character_id: Mapped[str | None] = mapped_column(ForeignKey("characters.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40), default="character_image")
    label: Mapped[str] = mapped_column(String(240))
    uri: Mapped[str] = mapped_column(Text)
    view_angle: Mapped[str] = mapped_column(String(80), default="unspecified")
    approved: Mapped[bool] = mapped_column(default=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Location(Base):
    __tablename__ = "locations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    visual_description: Mapped[str] = mapped_column(Text, default="")
    lighting_rules: Mapped[str] = mapped_column(Text, default="")
    geography_rules: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Prop(Base):
    __tablename__ = "props"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    continuity_rules: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
