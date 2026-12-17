
import sys
from pathlib import Path

import pytest

# Add the project folder to Python's import path
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

# Import functions from the CSV generator
from generate_from_csv import (
    create_safe_filename,
    read_and_validate_csv
)


# Test 1: Create a safe filename from a name
def test_create_safe_filename():
    assert create_safe_filename("Rabia Zafar") == "Rabia_Zafar.pdf"


# Test 2: Replace special characters in filenames
def test_create_safe_filename_with_special_characters():
    assert create_safe_filename("Ali@Khan!") == "Ali_Khan.pdf"


# Test 3: Read valid CSV records and identify invalid records
def test_read_and_validate_csv(tmp_path):
    csv_file = tmp_path / "test_certificates.csv"

    csv_file.write_text(
        "name,course\n"
        "Rabia Zafar,Mobile App Development\n"
        ",Graphic Design\n"
        "Hassan Raza,\n",
        encoding="utf-8"
    )

    valid_records, errors = read_and_validate_csv(csv_file)

    assert len(valid_records) == 1
    assert valid_records[0]["name"] == "Rabia Zafar"
    assert valid_records[0]["course"] == "Mobile App Development"

    assert len(errors) == 2
    assert "Row 3: Missing name" in errors
    assert "Row 4: Missing course" in errors


# Test 4: Check whether required CSV columns are present
def test_missing_csv_columns(tmp_path):
    csv_file = tmp_path / "invalid_certificates.csv"

    csv_file.write_text(
        "student,subject\n"
        "Rabia,Python\n",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        read_and_validate_csv(csv_file)
