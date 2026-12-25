
import sys
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

# Make the parent project folder available for importing api.py
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

import api


# Fake RQ job for testing without a real Redis job
class FakeJob:

    def __init__(self, job_id="test-job-123", finished=False):
        self.id = job_id
        self.meta = {}
        self.is_finished = finished
        self.saved = False

    def save_meta(self):
        self.saved = True

    def get_status(self, refresh=True):
        return "finished" if self.is_finished else "queued"


# Test existing Week 5 document generation
def test_create_document_returns_pdf(tmp_path, monkeypatch):

    monkeypatch.setenv(
        "CERTIFICATE_SECRET_KEY",
        "test-secret-key-for-tests"
    )

    # Use temporary folders for generated files
    monkeypatch.setattr(api, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(api, "QR_DIR", tmp_path / "qr_codes")

    with TestClient(api.app) as client:

        response = client.post(
            "/documents",
            json={
                "name": "Rabia Zafar",
                "course": "Mobile App Development"
            }
        )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")

    assert len(list(tmp_path.glob("Rabia_Zafar_*.pdf"))) == 1
    assert len(list((tmp_path / "qr_codes").glob("*.png"))) == 1


def test_create_document_missing_course_returns_422():

    with TestClient(api.app) as client:

        response = client.post(
            "/documents",
            json={
                "name": "Rabia Zafar"
            }
        )

    assert response.status_code == 422


# Prepare a temporary database for certificate verification tests
def prepare_verification_database(tmp_path, monkeypatch, modified=False):

    monkeypatch.setenv(
        "CERTIFICATE_SECRET_KEY",
        "test-secret-key-for-tests"
    )

    database_path = tmp_path / "verification_test.db"

    connection = sqlite3.connect(database_path)

    connection.execute("""
        CREATE TABLE templates (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            version INTEGER NOT NULL,
            file_path TEXT NOT NULL,
            UNIQUE(name, version)
        )
    """)

    connection.execute("""
        CREATE TABLE certificates (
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

    connection.execute("""
        INSERT INTO templates (id, name, version, file_path)
        VALUES (1, 'Test Template', 1, 'test.html')
    """)

    verification_id = "test-certificate-123"

    certificate_data = {
        "verification_id": verification_id,
        "recipient_name": "Rabia Zafar",
        "course": "Mobile App Development",
        "template_id": 1
    }

    signature = api.create_signature(certificate_data)

    stored_course = (
        "Changed Course"
        if modified
        else "Mobile App Development"
    )

    connection.execute("""
        INSERT INTO certificates
        (recipient_name, course, template_id, pdf_path, verification_id, signature)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        "Rabia Zafar",
        stored_course,
        1,
        "test.pdf",
        verification_id,
        signature
    ))

    connection.commit()
    connection.close()

    monkeypatch.setattr(
        api,
        "get_connection",
        lambda: sqlite3.connect(database_path)
    )

    return verification_id


# Test genuine certificate verification
def test_verify_genuine_certificate(tmp_path, monkeypatch):

    verification_id = prepare_verification_database(
        tmp_path,
        monkeypatch
    )

    with TestClient(api.app) as client:
        response = client.get(f"/verify/{verification_id}")

    assert response.status_code == 200
    assert "Genuine" in response.text
    assert "Rabia Zafar" in response.text


# Test modified certificate verification
def test_verify_modified_certificate_fails(tmp_path, monkeypatch):

    verification_id = prepare_verification_database(
        tmp_path,
        monkeypatch,
        modified=True
    )

    with TestClient(api.app) as client:
        response = client.get(f"/verify/{verification_id}")

    assert response.status_code == 200
    assert "Invalid Certificate" in response.text


# WEEK 6 TESTS


# Test bulk certificate job submission
def test_bulk_job_submission(monkeypatch):

    fake_job = FakeJob()
    fake_queue = type(
        "FakeQueue",
        (),
        {
            "enqueue": lambda self, *args: fake_job
        }
    )()

    monkeypatch.setattr(
        api,
        "certificate_queue",
        fake_queue
    )

    records = [
        {
            "name": f"Test Student {number}",
            "course": "Bulk Generation Test"
        }
        for number in range(1, 51)
    ]

    with TestClient(api.app) as client:

        response = client.post(
            "/bulk",
            json={"records": records}
        )

    assert response.status_code == 200

    data = response.json()

    assert data["job_id"] == "test-job-123"
    assert data["status"] == "queued"
    assert data["total"] == 50
    assert data["completed"] == 0
    assert data["progress"] == 0

    assert fake_job.saved is True


# Test rejection of fewer than 50 records
def test_bulk_rejects_fewer_than_50_records():

    records = [
        {
            "name": f"Test Student {number}",
            "course": "Bulk Generation Test"
        }
        for number in range(1, 10)
    ]

    with TestClient(api.app) as client:

        response = client.post(
            "/bulk",
            json={"records": records}
        )

    assert response.status_code == 422


# Test bulk job status and progress
def test_bulk_job_status(monkeypatch):

    fake_job = FakeJob(finished=True)

    fake_job.meta = {
        "total": 50,
        "completed": 50,
        "progress": 100
    }

    monkeypatch.setattr(
        api.Job,
        "fetch",
        lambda job_id, connection: fake_job
    )

    with TestClient(api.app) as client:

        response = client.get("/bulk/test-job-123")

    assert response.status_code == 200

    data = response.json()

    assert data["job_id"] == "test-job-123"
    assert data["status"] == "finished"
    assert data["total"] == 50
    assert data["completed"] == 50
    assert data["progress"] == 100


# Test downloading the completed bulk ZIP
def test_bulk_zip_download(tmp_path, monkeypatch):

    zip_file = tmp_path / "test_certificates.zip"
    zip_file.write_bytes(b"fake zip content")

    fake_job = FakeJob(finished=True)
    fake_job.meta = {
        "zip_file": str(zip_file)
    }

    monkeypatch.setattr(
        api.Job,
        "fetch",
        lambda job_id, connection: fake_job
    )

    with TestClient(api.app) as client:

        response = client.get(
            "/bulk/test-job-123/download"
        )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.content == b"fake zip content"
