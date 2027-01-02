from pathlib import Path
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.config import settings
from creatoros.models import Base, Project, User

if settings.database_url.startswith("sqlite"):
    Path("./data").mkdir(exist_ok=True)
database_url = settings.database_url.strip()
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+asyncpg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

engine = create_async_engine(database_url, echo=False)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Additive migration: preserve existing projects and their data.
        from sqlalchemy import inspect, text
        def migrate(sync_conn):
            columns = {item["name"] for item in inspect(sync_conn).get_columns("projects")}
            if "owner_id" not in columns:
                sync_conn.execute(text("ALTER TABLE projects ADD COLUMN owner_id VARCHAR(36) NULL"))
            sync_conn.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_owner_id ON projects (owner_id)"))
        await conn.run_sync(migrate)
    if settings.owner_email.strip():
        import uuid
        from sqlalchemy import select, text
        async with SessionLocal() as session:
            owner = await session.scalar(select(User).where(User.email == settings.owner_email.strip().lower()))
            if owner:
                owner.role = "owner"
            else:
                owner = User(id=str(uuid.uuid4()), email=settings.owner_email.strip().lower(),
                             password_hash="!setup-required!", role="owner", is_active=True)
                session.add(owner)
            await session.flush()
            await session.execute(text("UPDATE projects SET owner_id = :owner_id WHERE owner_id IS NULL"),
                                  {"owner_id": owner.id})
            await session.commit()
