from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from app.core.config import get_settings
from app.core.base import Base
from app.models import AuthSession, Expense, User  # noqa: F401
from app.models.account_tools import AuthLimit, ImportBatch, Notification, SampleLedger, UserPreference  # noqa: F401
from app.models.agent import AgentPreference, AgentSlot, AgentUsage, Approval, Conversation, Message  # noqa: F401
from app.models.ledger import Budget, Income  # noqa: F401
from app.models.planning import Contribution, RecurringOccurrence, RecurringSchedule, SavingsGoal  # noqa: F401

config = context.config
connection = config.attributes.get("connection")
if connection is None:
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
    if connection is not None:
        run_with_connection(connection)
        return
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.begin() as db:
        run_with_connection(db)


def run_with_connection(db) -> None:
    if db.dialect.name == "postgresql":
        # Acquire before reading alembic_version. The transaction releases it on success or failure.
        db.execute(text("SET LOCAL lock_timeout = '30s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(1741158701)"))
    context.configure(connection=db, target_metadata=target_metadata, compare_type=True)
    if connection is not None:
        check_permissions(db)
    with context.begin_transaction():
        context.run_migrations()


def check_permissions(db) -> None:
    usage, create, read_only = db.execute(text("""
        SELECT has_schema_privilege(current_schema(), 'USAGE'),
               has_schema_privilege(current_schema(), 'CREATE'),
               current_setting('transaction_read_only') = 'on'
    """)).one()
    if not usage:
        raise RuntimeError("The role needs USAGE on the target schema.")
    current = context.get_context().get_current_heads()
    if current != (context.get_head_revision(),):
        if read_only:
            raise RuntimeError("The database connection is read-only.")
        if not create:
            raise RuntimeError("The role needs CREATE on the target schema.")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
