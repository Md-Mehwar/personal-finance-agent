from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from app.core.config import get_settings
from app.core.database import Base
from app.models import AuthSession, Expense, User  # noqa: F401
from app.models.account_tools import AuthLimit, ImportBatch, Notification, SampleLedger, UserPreference  # noqa: F401
from app.models.agent import AgentPreference, AgentSlot, AgentUsage, Approval, Conversation, Message  # noqa: F401
from app.models.ledger import Budget, Income  # noqa: F401
from app.models.planning import Contribution, RecurringOccurrence, RecurringSchedule, SavingsGoal  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.begin() as connection:
        if connection.dialect.name == "postgresql":
            # Acquire before reading alembic_version. The transaction releases it on success or failure.
            connection.execute(text("SET LOCAL lock_timeout = '30s'"))
            connection.execute(text("SELECT pg_advisory_xact_lock(1741158701)"))
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
