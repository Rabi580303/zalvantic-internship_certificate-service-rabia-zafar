
import sqlite3
from pathlib import Path

# Database file location
BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "templates.db"


# Connect to the database
def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# Create database tables
def create_tables():
    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Store template names and versions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                version INTEGER NOT NULL,
                file_path TEXT NOT NULL,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active INTEGER DEFAULT 1,
                UNIQUE(name, version)
            )
        """)

        # Store certificates and the template version used
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS certificates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipient_name TEXT NOT NULL,
                course TEXT NOT NULL,
                template_id INTEGER NOT NULL,
                pdf_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                verification_id TEXT UNIQUE,
                signature TEXT,
                FOREIGN KEY (template_id) REFERENCES templates(id)
            )
        """)

        # Check existing certificate columns
        cursor.execute("PRAGMA table_info(certificates)")
        existing_columns = {
            column[1] for column in cursor.fetchall()
        }

        # Add verification ID if it does not exist
        if "verification_id" not in existing_columns:
            cursor.execute("""
                ALTER TABLE certificates
                ADD COLUMN verification_id TEXT
            """)

        # Add signature if it does not exist
        if "signature" not in existing_columns:
            cursor.execute("""
                ALTER TABLE certificates
                ADD COLUMN signature TEXT
            """)

        # WEEK 7: Store hashed API keys
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key_hash TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                revoked_at TIMESTAMP,
                last_used_at TIMESTAMP
            )
        """)

        # WEEK 7: Record important system actions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                api_key_id INTEGER,
                action TEXT NOT NULL,
                target_id TEXT,
                details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (api_key_id) REFERENCES api_keys(id)
            )
        """)

        # WEEK 7: Store revoked certificates
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS revoked_certificates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                verification_id TEXT NOT NULL UNIQUE,
                reason TEXT,
                revoked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                revoked_by INTEGER,
                FOREIGN KEY (revoked_by) REFERENCES api_keys(id)
            )
        """)

        # WEEK 7: Track API requests for rate limiting
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rate_limit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                api_key_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (api_key_id) REFERENCES api_keys(id)
            )
        """)

        connection.commit()

    finally:
        connection.close()


if __name__ == "__main__":
    create_tables()
    print("Database and tables created successfully.")
