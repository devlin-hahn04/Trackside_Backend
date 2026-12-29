from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from trackside.config import database_url


def migrate(connection):
    context.configure(connection=connection, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    migrate(provided)
else:
    engine = create_engine(
        database_url(),
        poolclass=NullPool,
        connect_args={
            "connect_timeout": 5,
            "options": "-c statement_timeout=10000 -c lock_timeout=3000",
        },
    )
    with engine.connect() as connection:
        migrate(connection)
    engine.dispose()
