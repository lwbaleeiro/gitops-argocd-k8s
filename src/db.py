import os
import json
import logging
import psycopg2
from psycopg2.extras import RealDictCursor

logger = logging.getLogger("db")

DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "demo")
DB_USER = os.getenv("DB_USER", "admin-user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "senha-secreta-banco")


def get_db_connection():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        connect_timeout=5,
    )


def init_db():
    """Ensure the processed_loads table exists in the database."""
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_loads (
                    id SERIAL PRIMARY KEY,
                    payload_id VARCHAR(64) NOT NULL,
                    item_count INT NOT NULL,
                    payload_size_bytes INT NOT NULL,
                    items JSONB,
                    source VARCHAR(50) DEFAULT 'producer',
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
        conn.commit()
        conn.close()
        logger.info("Database verified successfully (processed_loads table ready).")
    except Exception as e:
        logger.warning(f"Warning initializing DB table: {e}")


def insert_load(payload_id: str, item_count: int, payload_size_bytes: int, items: list, source: str = "worker"):
    """Insert a processed load record into PostgreSQL."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO processed_loads (payload_id, item_count, payload_size_bytes, items, source)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id;
                """,
                (payload_id, item_count, payload_size_bytes, json.dumps(items), source),
            )
            inserted_id = cur.fetchone()[0]
        conn.commit()
        return inserted_id
    finally:
        conn.close()


def get_loads(limit: int = 50):
    """Return the most recent processed loads."""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, payload_id, item_count, payload_size_bytes, items, source,
                       to_char(created_at, 'YYYY-MM-DD HH24:MI:SS') as created_at
                FROM processed_loads
                ORDER BY id DESC
                LIMIT %s;
                """,
                (limit,),
            )
            return cur.fetchall()
    finally:
        conn.close()


def check_db_health():
    """Check whether PostgreSQL is reachable."""
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
        conn.close()
        return True, "Connected"
    except Exception as e:
        return False, str(e)

