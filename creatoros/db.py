from pathlib import Path
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.config import settings
from creatoros.models import Base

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
        # Safe additive migration for databases created before account ownership.
        if engine.dialect.name == "postgresql":
            await conn.execute(text("ALTER TABLE projects ADD COLUMN IF NOT EXISTS owner_id VARCHAR(36)"))
        elif engine.dialect.name == "sqlite":
            columns = await conn.run_sync(lambda sync_conn: __import__("sqlalchemy").inspect(sync_conn).get_columns("projects"))
            if not any(column["name"] == "owner_id" for column in columns):
                await conn.execute(text("ALTER TABLE projects ADD COLUMN owner_id VARCHAR(36)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_projects_owner_id ON projects (owner_id)"))
