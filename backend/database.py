import os
from dotenv import load_dotenv

env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(env_path):
    load_dotenv(dotenv_path=env_path, override=True)
else:
    load_dotenv(override=True)

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker, declarative_base

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "fras.db").replace("\\", "/")
DATABASE_URL = os.getenv("DATABASE_URL", "")
if not DATABASE_URL or DATABASE_URL.startswith("sqlite:///.") or "sqlite:///" in DATABASE_URL and not os.path.isabs(DATABASE_URL.replace("sqlite:///", "")):
    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH}"
# SQLAlchemy 2.1+ maps plain "postgresql://" to psycopg v3, but this project ships psycopg2
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len("postgresql://"):]
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len("postgres://"):]


if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(
        DATABASE_URL,
        pool_size=20,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=True
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def migrate_db():
    """Add missing columns to existing tables (SQLite + PostgreSQL compatible)."""
    insp = inspect(engine)
    tables = insp.get_table_names()

    # SQLite accepts integer 0/1 for boolean; PostgreSQL requires TRUE/FALSE literal
    is_sqlite = DATABASE_URL.startswith("sqlite")
    bool_false = "DEFAULT 0" if is_sqlite else "DEFAULT FALSE"

    migrations = {
        "users": {
            "facility_code": "VARCHAR(20)",
            "province": "VARCHAR(100)",
            "ward": "VARCHAR(100)",
            "latitude": "FLOAT",
            "longitude": "FLOAT",
            "facility_types": "VARCHAR(500)",
            "management_team": "VARCHAR(300)",
            "facility_type_label": "VARCHAR(300)",
            "land_area": "FLOAT",
            "built_area": "FLOAT",
            "workers_office": "INTEGER",
            "workers_after": "INTEGER",
        },
        "assessments": {
            "latitude": "FLOAT",
            "longitude": "FLOAT",
            "is_demo": f"BOOLEAN {bool_false}",
            "mitigation_data": "TEXT",
            "tracking_code": "VARCHAR(16)",
            "client_ip": "VARCHAR(64)",
            "user_agent": "VARCHAR(300)",
            "device_id": "VARCHAR(64)",
            "form_opened_at": "TIMESTAMP",
            "active_seconds": "INTEGER",
            "device_lat": "FLOAT",
            "device_lng": "FLOAT",
            "device_accuracy": "FLOAT",
        },
    }

    with engine.connect() as conn:
        for table_name, columns in migrations.items():
            if table_name not in tables:
                continue
            existing_cols = {c["name"] for c in insp.get_columns(table_name)}
            for col_name, col_type in columns.items():
                if col_name not in existing_cols:
                    try:
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))
                        conn.commit()
                        print(f"[migrate] Added column {table_name}.{col_name}")
                    except Exception as e:
                        print(f"[migrate] WARN: Could not add {table_name}.{col_name}: {e}")
                        conn.rollback()

        # Chỉ mục phục vụ bảng theo dõi theo đội, lọc xã phường (44.000+ cơ sở)
        for ddl in (
            "CREATE INDEX IF NOT EXISTS ix_users_management_team ON users (management_team)",
            "CREATE INDEX IF NOT EXISTS ix_users_ward ON users (ward)",
            "CREATE INDEX IF NOT EXISTS ix_assessments_user_status ON assessments (user_id, status)",
            "CREATE INDEX IF NOT EXISTS ix_assessments_client_ip ON assessments (client_ip)",
            "CREATE INDEX IF NOT EXISTS ix_assessments_device_id ON assessments (device_id)",
        ):
            try:
                conn.execute(text(ddl))
                conn.commit()
            except Exception as e:
                print(f"[migrate] WARN index: {e}")
                conn.rollback()

        if "users" in tables:
            try:
                from utils.facility_import import merge_team_aliases
                n = merge_team_aliases(conn)
                conn.commit()
                if n:
                    print(f"[migrate] Gộp tên đội trùng: {n} tài khoản")
            except Exception as e:
                print(f"[migrate] WARN gộp tên đội: {e}")
                conn.rollback()

        if not is_sqlite and "users" in tables:
            try:
                conn.execute(text("ALTER TABLE users ALTER COLUMN full_name TYPE TEXT"))
                conn.execute(text("ALTER TABLE users ALTER COLUMN organization TYPE TEXT"))
                conn.commit()
                print("[migrate] Altered users.full_name and organization to TEXT")
            except Exception as e:
                conn.rollback()
