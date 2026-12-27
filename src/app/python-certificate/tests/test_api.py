
import sys
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Make the parent project folder available for importing api.py
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

import api
import security


# Test-only API key. Never use this as a real API key.
TEST_API_KEY = "test-api-key-for-week-7"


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


# Prepare a temporary database for authenticated API tests
@pytest.fixture
def authenticated_headers(tmp_path, monkeypatch):

    database_path = tmp_path / "week7_test.db"

    connection = sqlite3.connect(database_path)

    connection.executescript("""
        CREATE TABLE api_keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key_hash TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            revoked_at TIMESTAMP,
            last_used_at TIMESTAMP
        );

        CREATE TABLE rate_limit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            api_key_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (api_key_id) REFERENCES api_keys(id)
        );

        CREATE TABLE audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            api_key_id INTEGER,
            action TEXT NOT NULL,
            target_id TEXT,
            details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            version INTEGER NOT NULL,
            file_path TEXT NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            UNIQUE(name, version)
        );

        CREATE TABLE certificates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_name TEXT NOT NULL,
            course TEXT NOT NULL,
            template_id INTEGER NOT NULL,
            pdf_path TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            verification_id TEXT UNIQUE,
            signature TEXT
        );

        CREATE TABLE revoked_certificates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            verification_id TEXT NOT NULL UNIQUE,
            reason TEXT,
            revoked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            revoked_by INTEGER
        );
    """)

    key_hash = security.hash_api_key(TEST_API_KEY)

    connection.execute(
        """
        INSERT INTO api_keys (key_hash, name)
        VALUES (?, ?)
        """,
        (key_hash, "Week 7 Test Key")
    )

    connection.commit()
    connection.close()

    # Both modules must use the same temporary database
    def test_connection():
        return sqlite3.connect(database_path)

    monkeypatch.setattr(api, "get_connection", test_connection)
    monkeypatch.setattr(security, "get_connection", test_connection)

    return {"X-API-Key": TEST_API_KEY}


# Test missing API key
def test_missing_api_key_returns_401():

    with TestClient(api.app) as client:
        response = client.get("/templates")

    assert response.status_code == 401
    assert response.json()["detail"] == "API key is required."


# Test invalid API key
def test_invalid_api_key_returns_401(authenticated_headers):

    with TestClient(api.app) as client:
        response = client.get(
            "/templates",
            headers={"X-API-Key": "invalid-test-key"}
        )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API key."


# Test revoked API key
def test_revoked_api_key_returns_401(
    authenticated_headers,
    monkeypatch
):

    connection = security.get_connection()

    connection.execute(
        """
        UPDATE api_keys
        SET revoked_at = CURRENT_TIMESTAMP
        WHERE id = 1
        """
    )

    connection.commit()
    connection.close()

    with TestClient(api.app) as client:
        response = client.get(
            "/templates",
            headers=authenticated_headers
        )

    assert response.status_code == 401
    assert "revoked" in response.json()["detail"].lower()


# Test rate limiting
def test_rate_limit_returns_429(
    authenticated_headers,
    monkeypatch
):

    monkeypatch.setattr(security, "RATE_LIMIT", 2)

    fake_job = FakeJob()

    monkeypatch.setattr(
        api.Job,
        "fetch",
        lambda job_id, connection: fake_job
    )

    with TestClient(api.app) as client:

        first_response = client.get(
            "/bulk/test-job-123",
            headers=authenticated_headers
        )

        second_response = client.get(
            "/bulk/test-job-123",
            headers=authenticated_headers
        )

        third_response = client.get(
            "/bulk/test-job-123",
            headers=authenticated_headers
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert third_response.status_code == 429


# Test existing Week 5 document generation
def test_create_document_returns_pdf(
    tmp_path,
    monkeypatch,
    authenticated_headers
):

    monkeypatch.setenv(
        "CERTIFICATE_SECRET_KEY",
        "test-secret-key-for-tests"
    )

    # Prepare a temporary template
    template_file = tmp_path / "test_template.html"

    template_file.write_text(
        """
        <html>
        <body>
            <h1>Certificate</h1>
            <p>{{ name }}</p>
            <p>{{ role }}</p>
        </body>
        </html>
        """,
        encoding="utf-8"
    )

    connection = api.get_connection()

    connection.execute(
        """
        INSERT INTO templates (id, name, version, file_path)
        VALUES (1, 'default', 2, ?)
        """,
        (str(template_file),)
    )

    connection.commit()
    connection.close()

    # Use temporary folders for generated files
    monkeypatch.setattr(api, "OUTPUT_DIR", tmp_path)

    test_qr_dir = tmp_path / "qr_codes"

    monkeypatch.setattr(api, "QR_DIR", test_qr_dir)

    test_qr_dir.mkdir(exist_ok=True)

    with TestClient(api.app) as client:

        response = client.post(
            "/documents",
            json={
                "name": "Rabia Zafar",
                "course": "Mobile App Development"
            },
            headers=authenticated_headers
        )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")

    assert len(list(tmp_path.glob("Rabia_Zafar_*.pdf"))) == 1
    assert len(list(test_qr_dir.glob("*.png"))) == 1

    # WEEK 7: Check certificate generation audit log
    connection = security.get_connection()

    audit = connection.execute(
        """
        SELECT action, target_id
        FROM audit_logs
        WHERE action = 'certificate_generated'
        """
    ).fetchone()

    connection.close()

    assert audit is not None
    assert audit[0] == "certificate_generated"


# Test missing course validation
def test_create_document_missing_course_returns_422(
    authenticated_headers
):

    with TestClient(api.app) as client:

        response = client.post(
            "/documents",
            json={
                "name": "Rabia Zafar"
            },
            headers=authenticated_headers
        )

    assert response.status_code == 422


# Prepare a temporary database for certificate verification tests
def prepare_verification_database(
    tmp_path,
    monkeypatch,
    modified=False
):

    monkeypatch.setenv(
        "CERTIFICATE_SECRET_KEY",
        "test-secret-key-for-tests"
    )

    database_path = tmp_path / "verification_test.db"

    connection = sqlite3.connect(database_path)

    connection.executescript("""
        CREATE TABLE templates (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            version INTEGER NOT NULL,
            file_path TEXT NOT NULL,
            UNIQUE(name, version)
        );

        CREATE TABLE certificates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_name TEXT NOT NULL,
            course TEXT NOT NULL,
            template_id INTEGER NOT NULL,
            pdf_path TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            verification_id TEXT UNIQUE,
            signature TEXT
        );

        CREATE TABLE revoked_certificates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            verification_id TEXT NOT NULL UNIQUE,
            reason TEXT,
            revoked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            revoked_by INTEGER
        );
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
        (recipient_name, course, template_id, pdf_path,
         verification_id, signature)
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


# WEEK 7: Test certificate revocation
def test_revoke_certificate_and_verify(
    tmp_path,
    monkeypatch,
    authenticated_headers
):

    verification_id = prepare_verification_database(
        tmp_path,
        monkeypatch
    )

    with TestClient(api.app) as client:

        revoke_response = client.post(
            f"/certificates/{verification_id}/revoke",
            json={"reason": "Issued incorrectly"},
            headers=authenticated_headers
        )

        verify_response = client.get(
            f"/verify/{verification_id}"
        )

    assert revoke_response.status_code == 200
    assert revoke_response.json()["status"] == "revoked"

    assert verify_response.status_code == 200
    assert "Certificate Revoked" in verify_response.text
    assert "Issued incorrectly" in verify_response.text
    assert "Genuine" not in verify_response.text


# WEEK 7: Test duplicate certificate revocation
def test_revoke_certificate_twice_returns_409(
    tmp_path,
    monkeypatch,
    authenticated_headers
):

    verification_id = prepare_verification_database(
        tmp_path,
        monkeypatch
    )

    with TestClient(api.app) as client:

        first_response = client.post(
            f"/certificates/{verification_id}/revoke",
            json={"reason": "Incorrect issue"},
            headers=authenticated_headers
        )

        second_response = client.post(
            f"/certificates/{verification_id}/revoke",
            json={"reason": "Duplicate request"},
            headers=authenticated_headers
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 409


# WEEK 6 TESTS


# Test bulk certificate job submission
def test_bulk_job_submission(
    monkeypatch,
    authenticated_headers
):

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
            json={"records": records},
            headers=authenticated_headers
        )

    assert response.status_code == 200

    data = response.json()

    assert data["job_id"] == "test-job-123"
    assert data["status"] == "queued"
    assert data["total"] == 50
    assert data["completed"] == 0
    assert data["progress"] == 0

    assert fake_job.saved is True

    # WEEK 7: Check bulk-job audit log
    connection = security.get_connection()

    audit = connection.execute(
        """
        SELECT action, target_id
        FROM audit_logs
        WHERE action = 'bulk_job_submitted'
        """
    ).fetchone()

    connection.close()

    assert audit is not None
    assert audit[0] == "bulk_job_submitted"
    assert audit[1] == "test-job-123"


# Test rejection of fewer than 50 records
def test_bulk_rejects_fewer_than_50_records(
    authenticated_headers
):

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
            json={"records": records},
            headers=authenticated_headers
        )

    assert response.status_code == 422


# Test bulk job status and progress
def test_bulk_job_status(
    monkeypatch,
    authenticated_headers
):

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

        response = client.get(
            "/bulk/test-job-123",
            headers=authenticated_headers
        )

    assert response.status_code == 200

    data = response.json()

    assert data["job_id"] == "test-job-123"
    assert data["status"] == "finished"
    assert data["total"] == 50
    assert data["completed"] == 50
    assert data["progress"] == 100


# Test downloading the completed bulk ZIP
def test_bulk_zip_download(
    tmp_path,
    monkeypatch,
    authenticated_headers
):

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
            "/bulk/test-job-123/download",
            headers=authenticated_headers
        )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.content == b"fake zip content"
