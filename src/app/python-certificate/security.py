
import hashlib
import secrets

from fastapi import Header, HTTPException

from database.database import get_connection


# WEEK 7: Rate limit settings
RATE_LIMIT = 60
RATE_LIMIT_WINDOW_SECONDS = 60


# Generate a secure API key
def generate_api_key():
    return secrets.token_urlsafe(32)


# Convert an API key into a SHA-256 hash
def hash_api_key(api_key):
    return hashlib.sha256(
        api_key.encode("utf-8")
    ).hexdigest()


# Save the API key hash in the database
def create_api_key(name):
    api_key = generate_api_key()
    key_hash = hash_api_key(api_key)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO api_keys (key_hash, name)
            VALUES (?, ?)
            """,
            (key_hash, name)
        )

        connection.commit()
        api_key_id = cursor.lastrowid

        return api_key, api_key_id

    finally:
        connection.close()


# WEEK 7: Check and apply rate limiting
def check_rate_limit(cursor, api_key_id):
    window = f"-{RATE_LIMIT_WINDOW_SECONDS} seconds"

    # Remove expired request records
    cursor.execute(
        """
        DELETE FROM rate_limit_events
        WHERE api_key_id = ?
        AND created_at < datetime('now', ?)
        """,
        (api_key_id, window)
    )

    # Count requests within the current time window
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM rate_limit_events
        WHERE api_key_id = ?
        AND created_at >= datetime('now', ?)
        """,
        (api_key_id, window)
    )

    request_count = cursor.fetchone()[0]

    if request_count >= RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again later."
        )

    # Record this accepted request
    cursor.execute(
        """
        INSERT INTO rate_limit_events (api_key_id)
        VALUES (?)
        """,
        (api_key_id,)
    )


# Authenticate incoming API requests
def require_api_key(
    x_api_key: str | None = Header(
        default=None,
        alias="X-API-Key"
    )
):
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="API key is required."
        )

    key_hash = hash_api_key(x_api_key)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT id, revoked_at
            FROM api_keys
            WHERE key_hash = ?
            """,
            (key_hash,)
        )

        api_key_record = cursor.fetchone()

        if api_key_record is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid API key."
            )

        api_key_id, revoked_at = api_key_record

        if revoked_at is not None:
            raise HTTPException(
                status_code=401,
                detail="This API key has been revoked."
            )

        # Apply rate limiting
        check_rate_limit(cursor, api_key_id)

        # Update last-used time
        cursor.execute(
            """
            UPDATE api_keys
            SET last_used_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (api_key_id,)
        )

        connection.commit()

        return api_key_id

    finally:
        connection.close()


# Record an action in the audit log
def record_audit_log(
    api_key_id,
    action,
    target_id=None,
    details=None
):
    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO audit_logs
            (api_key_id, action, target_id, details)
            VALUES (?, ?, ?, ?)
            """,
            (api_key_id, action, target_id, details)
        )

        connection.commit()

    finally:
        connection.close()


# Generate and store an initial API key when run directly
if __name__ == "__main__":
    api_key, api_key_id = create_api_key("Initial API Key")

    print("API key created successfully.")
    print("API key ID:", api_key_id)
    print("SAVE THIS KEY NOW. It will not be shown again:")
    print(api_key)
