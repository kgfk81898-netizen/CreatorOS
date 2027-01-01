from pathlib import Path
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
