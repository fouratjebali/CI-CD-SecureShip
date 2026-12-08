"""Shared PostgreSQL storage, with SQLite available for local tests."""

from functools import lru_cache

from sqlalchemy import Boolean, Column, Integer, MetaData, String, Table, create_engine, select, text
from sqlalchemy.engine import make_url

from app.config import get_settings


metadata = MetaData()
tasks = Table(
    "tasks", metadata,
    Column("id", Integer, primary_key=True),
    Column("title", String(200), nullable=False),
    Column("description", String(5000), nullable=False, default=""),
    Column("done", Boolean, nullable=False, default=False),
)


@lru_cache(maxsize=1)
def get_engine():
    url = make_url(get_settings().DATABASE_URL)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    options = {"pool_pre_ping": True}
    if url.drivername == "sqlite":
        options["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **options)


def init_db():
    engine = get_engine()
    # Serialize initial schema creation when multiple replicas start together.
    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(734208)"))
        metadata.create_all(connection)


def database_ready():
    with get_engine().connect() as connection:
        connection.execute(select(tasks.c.id).limit(1))


def list_tasks():
    with get_engine().connect() as connection:
        return [dict(row) for row in connection.execute(select(tasks).order_by(tasks.c.id)).mappings()]


def create_task(title, description):
    with get_engine().begin() as connection:
        result = connection.execute(tasks.insert().values(title=title, description=description, done=False).returning(tasks))
        return dict(result.mappings().one())


def get_task(task_id):
    with get_engine().connect() as connection:
        row = connection.execute(select(tasks).where(tasks.c.id == task_id)).mappings().first()
        return dict(row) if row else None


def complete_task(task_id):
    with get_engine().begin() as connection:
        row = connection.execute(tasks.update().where(tasks.c.id == task_id).values(done=True).returning(tasks)).mappings().first()
        return dict(row) if row else None


def delete_task(task_id):
    with get_engine().begin() as connection:
        return connection.execute(tasks.delete().where(tasks.c.id == task_id)).rowcount > 0


def get_task_by_title_safe(title):
    with get_engine().connect() as connection:
        return [dict(row) for row in connection.execute(select(tasks).where(tasks.c.title == title)).mappings()]
