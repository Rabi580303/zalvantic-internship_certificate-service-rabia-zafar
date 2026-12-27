
import sqlite3
import shutil
import re
from pathlib import Path, PureWindowsPath

from database.database import get_connection, DATABASE_PATH


# Folder where uploaded template versions will be stored
BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_STORAGE = BASE_DIR / "database" / "template_versions"

TEMPLATE_STORAGE.mkdir(parents=True, exist_ok=True)


# Resolve stored template paths on both Windows and Linux
def resolve_template_path(file_path):

    stored_path = Path(file_path)

    # Use the original path if it exists
    if stored_path.is_file():
        return stored_path

    # Handle paths originally saved on Windows
    filename = PureWindowsPath(str(file_path)).name
    fallback_path = TEMPLATE_STORAGE / filename

    if fallback_path.is_file():
        return fallback_path

    return stored_path


# Upload and register a new template version
def upload_template(source_file, template_name):

    source_file = Path(source_file)

    if not source_file.is_file():
        raise FileNotFoundError("Template file does not exist.")

    if source_file.suffix.lower() != ".html":
        raise ValueError("Only HTML templates are allowed.")

    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", template_name.strip())

    if not safe_name:
        raise ValueError("Template name cannot be empty.")

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT MAX(version) FROM templates WHERE name = ?",
        (safe_name,)
    )

    result = cursor.fetchone()
    new_version = (result[0] or 0) + 1

    # Save each version as a separate file
    destination = TEMPLATE_STORAGE / f"{safe_name}_v{new_version}.html"
    shutil.copy2(source_file, destination)

    cursor.execute(
        """
        INSERT INTO templates (name, version, file_path)
        VALUES (?, ?, ?)
        """,
        (safe_name, new_version, str(destination))
    )

    connection.commit()
    connection.close()

    return new_version


# List all registered templates
def list_templates():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT id, name, version, file_path, uploaded_at, is_active
        FROM templates
        ORDER BY name, version
        """
    )

    templates = cursor.fetchall()
    connection.close()

    return templates
