import os
import stat
from pathlib import Path

from alembic import context

from app.config import get_settings
from app.db import dispose_engine, get_engine
from app.logging import configure_logging
from app.models import Base

settings = get_settings()
configure_logging(settings.log_level)


def run_migrations() -> None:
    path = Path(settings.sqlite_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with get_engine().connect() as connection:
        # Batch table rebuilds need foreign keys off, and the pragma is a no-op inside
        # a transaction: set it on the raw driver connection before SQLAlchemy begins one.
        connection.connection.driver_connection.execute("PRAGMA foreign_keys=OFF")
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            render_as_batch=True,
            transactional_ddl=True,
        )
        current = context.get_context().get_current_revision()
        known = {r.revision for r in context.script.walk_revisions()}
        if current is not None and current not in known:
            raise SystemExit(f"database is at unknown revision {current!r}")
        with context.begin_transaction():
            context.run_migrations()
    dispose_engine()
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


if context.is_offline_mode():
    raise SystemExit("offline migrations are not supported")
run_migrations()
