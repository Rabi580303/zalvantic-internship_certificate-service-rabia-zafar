
import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Make the parent project folder available for importing api.py
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

import api


def test_create_document_returns_pdf(tmp_path, monkeypatch):

    # Use a temporary folder for the generated PDF
    monkeypatch.setattr(api, "OUTPUT_DIR", tmp_path)

    with TestClient(api.app) as client:

        response = client.post(
            "/documents",
            json={
                "name": "Rabia Zafar",
                "course": "Mobile App Development"
            }
        )

    # Check successful response
    assert response.status_code == 200

    # Check that the response is a PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")

    # Check that the PDF was created
    assert len(list(tmp_path.glob("Rabia_Zafar_*.pdf"))) == 1


def test_create_document_missing_course_returns_422():

    with TestClient(api.app) as client:

        response = client.post(
            "/documents",
            json={
                "name": "Rabia Zafar"
            }
        )

    # Check validation error
    assert response.status_code == 422
