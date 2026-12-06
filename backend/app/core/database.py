"""Async SQLAlchemy database engine and session management."""
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase
from app.core.config import get_settings

settings = get_settings()

engine_kwargs = {"echo": settings.DEBUG}
if not settings.DATABASE_URL.startswith("sqlite"):
    engine_kwargs.update({
        "pool_size": 20,
        "max_overflow": 10,
        "pool_pre_ping": True,
    })

engine = create_async_engine(
    settings.DATABASE_URL,
    **engine_kwargs,
)

# Apply SQLite WAL mode & performance tuning PRAGMAs to all connections
if engine.sync_engine.dialect.name == "sqlite":
    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA cache_size=-64000")
            cursor.execute("PRAGMA busy_timeout=5000")
        finally:
            cursor.close()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    """FastAPI dependency for database sessions."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create all tables on startup and ensure new columns and indexes exist on legacy DBs."""
    from sqlalchemy import text
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for migration_sql in (
            "ALTER TABLE menu_categories ADD COLUMN station VARCHAR(50)",
            "ALTER TABLE menu_items ADD COLUMN station VARCHAR(50)",
            "ALTER TABLE menu_items ADD COLUMN ai_notes TEXT",
            "ALTER TABLE orders ADD COLUMN delivery_address TEXT",
            "ALTER TABLE restaurants ADD COLUMN default_delivery_fee FLOAT DEFAULT 25.0",
            "ALTER TABLE orders ADD COLUMN delivery_fee NUMERIC(10, 2) DEFAULT 0.0",
            "ALTER TABLE orders ADD COLUMN discount_amount NUMERIC(10, 2) DEFAULT 0.0",
            "UPDATE restaurants SET default_delivery_fee = 25.0 WHERE default_delivery_fee IS NULL",
            "UPDATE orders SET delivery_fee = 0.0 WHERE delivery_fee IS NULL",
            "UPDATE orders SET discount_amount = 0.0 WHERE discount_amount IS NULL",
            "DROP INDEX IF EXISTS ix_orders_order_number",
            "CREATE INDEX IF NOT EXISTS ix_orders_order_number ON orders (order_number)",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_restaurant_order_number ON orders (restaurant_id, order_number)",
            "CREATE INDEX IF NOT EXISTS ix_orders_rest_status_created ON orders (restaurant_id, status, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_calls_rest_created ON calls (restaurant_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_menu_items_cat_avail ON menu_items (category_id, is_active, is_available)",
            "CREATE INDEX IF NOT EXISTS ix_escalations_rest_status ON escalations (restaurant_id, status)",
        ):
            try:
                await conn.execute(text(migration_sql))
            except Exception:
                pass

