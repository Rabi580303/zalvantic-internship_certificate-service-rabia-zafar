
from pathlib import Path
import tempfile
import uuid
import os
import base64
import html
import sqlite3

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from jinja2 import Environment
from weasyprint import HTML

from rq.job import Job
from rq.exceptions import NoSuchJobError

from database.database import get_connection
from security import require_api_key, record_audit_log
from template_manager import upload_template, list_templates
from verification import (
    generate_certificate_id,
    create_signature,
    verify_signature,
    create_qr_code
)

from queue_config import redis_connection, certificate_queue
from bulk_jobs import generate_bulk_certificates


# Locate project folders
BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"
QR_DIR = OUTPUT_DIR / "qr_codes"

OUTPUT_DIR.mkdir(exist_ok=True)
QR_DIR.mkdir(exist_ok=True)

# Verification website address
BASE_URL = os.environ.get(
    "CERTIFICATE_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

# Create FastAPI application
app = FastAPI(title="Certificate Generator API")


# Request model for certificate generation
class DocumentRequest(BaseModel):
    name: str = Field(min_length=1)
    course: str = Field(min_length=1)
    template_id: int | None = None


# Request model for uploading a template
class TemplateUploadRequest(BaseModel):
    name: str = Field(min_length=1)
    html_content: str = Field(min_length=1)


# Request model for one certificate in a bulk job
class BulkCertificateRecord(BaseModel):
    name: str = Field(min_length=1)
    course: str = Field(min_length=1)


# Request model for bulk certificate generation
class BulkDocumentRequest(BaseModel):
    records: list[BulkCertificateRecord] = Field(min_length=50)
    template_id: int | None = None


# WEEK 7: Request model for certificate revocation
class RevokeCertificateRequest(BaseModel):
    reason: str = Field(
        default="No reason provided",
        min_length=1
    )


# List all templates and their versions
# WEEK 7: API key required
@app.get("/templates")
def get_templates(
    api_key_id: int = Depends(require_api_key)
):
    templates = list_templates()

    return [
        {
            "id": item[0],
            "name": item[1],
            "version": item[2],
            "file_path": item[3],
            "uploaded_at": item[4],
            "is_active": item[5]
        }
        for item in templates
    ]


# Upload a new HTML template
# WEEK 7: API key required + audit logging
@app.post("/templates")
def create_template(
    request: TemplateUploadRequest,
    api_key_id: int = Depends(require_api_key)
):
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".html",
            encoding="utf-8",
            delete=False
        ) as temp_file:

            temp_file.write(request.html_content)
            temp_path = Path(temp_file.name)

        version = upload_template(temp_path, request.name)

        # WEEK 7: Record template upload
        record_audit_log(
            api_key_id,
            "template_uploaded",
            target_id=request.name,
            details=f"Version: {version}"
        )

        return {
            "message": "Template uploaded successfully",
            "name": request.name,
            "version": version
        }

    except (ValueError, FileNotFoundError) as error:
        raise HTTPException(status_code=400, detail=str(error))

    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()


# Generate a PDF using a selected template version
# WEEK 7: API key required + audit logging
@app.post("/documents")
def create_document(
    request: DocumentRequest,
    api_key_id: int = Depends(require_api_key)
):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        if request.template_id is not None:
            cursor.execute(
                """
                SELECT id, file_path
                FROM templates
                WHERE id = ?
                """,
                (request.template_id,)
            )
        else:
            cursor.execute(
                """
                SELECT id, file_path
                FROM templates
                ORDER BY id DESC
                LIMIT 1
                """
            )

        selected_template = cursor.fetchone()

        if selected_template is None:
            raise HTTPException(
                status_code=404,
                detail="No template found. Upload a template first."
            )

        template_id = selected_template[0]
        template_path = Path(selected_template[1])

        if not template_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Template file not found."
            )

        # Prepare certificate information
        recipient_name = request.name.strip()
        course = request.course.strip()

        verification_id = generate_certificate_id()

        certificate_data = {
            "verification_id": verification_id,
            "recipient_name": recipient_name,
            "course": course,
            "template_id": template_id
        }

        # Create security signature
        signature = create_signature(certificate_data)

        # Create verification URL
        verification_url = (
            f"{BASE_URL}/verify/{verification_id}"
        )

        # Generate QR code
        qr_file = QR_DIR / f"{verification_id}.png"

        create_qr_code(
            verification_url,
            qr_file
        )

        # Convert QR image into base64
        qr_image_data = base64.b64encode(
            qr_file.read_bytes()
        ).decode("utf-8")

        qr_data_uri = (
            f"data:image/png;base64,{qr_image_data}"
        )

        # Read and render the selected template
        environment = Environment()

        template = environment.from_string(
            template_path.read_text(encoding="utf-8")
        )

        html_content = template.render(
            name=recipient_name,
            role=course
        )

        # Add QR code to the certificate
        qr_html = f"""
        <div style="text-align:center; margin-top:20px;">
            <img
                src="{qr_data_uri}"
                alt="Certificate Verification QR Code"
                width="110"
                height="110"
            >
            <p style="font-size:10px;">
                Certificate ID: {html.escape(verification_id)}
            </p>
        </div>
        """

        if "</body>" in html_content.lower():
            body_position = html_content.lower().rfind("</body>")

            html_content = (
                html_content[:body_position]
                + qr_html
                + html_content[body_position:]
            )
        else:
            html_content += qr_html

        safe_name = "".join(
            character if character.isalnum() else "_"
            for character in recipient_name
        ).strip("_") or "certificate"

        # Give every generated PDF a unique filename
        pdf_file = OUTPUT_DIR / (
            f"{safe_name}_{uuid.uuid4().hex[:8]}.pdf"
        )

        HTML(
            string=html_content,
            base_url=str(TEMPLATE_DIR)
        ).write_pdf(str(pdf_file))

        # Save certificate and verification information
        cursor.execute(
            """
            INSERT INTO certificates
            (
                recipient_name,
                course,
                template_id,
                pdf_path,
                verification_id,
                signature
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                recipient_name,
                course,
                template_id,
                str(pdf_file),
                verification_id,
                signature
            )
        )

        connection.commit()

        # WEEK 7: Record certificate generation
        record_audit_log(
            api_key_id,
            "certificate_generated",
            target_id=verification_id,
            details=f"Recipient: {recipient_name}"
        )

        return FileResponse(
            path=pdf_file,
            media_type="application/pdf",
            filename=pdf_file.name
        )

    finally:
        connection.close()


# Public certificate verification page
# No API key required
# WEEK 7: Check revocation before showing genuine status
@app.get("/verify/{verification_id}", response_class=HTMLResponse)
def verify_certificate(verification_id: str):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT recipient_name, course, template_id, signature
            FROM certificates
            WHERE verification_id = ?
            """,
            (verification_id,)
        )

        certificate = cursor.fetchone()

        if certificate is None:
            return HTMLResponse(
                content="""
                <h1>Certificate Not Found</h1>
                <p>This certificate could not be found.</p>
                """,
                status_code=404
            )

        # WEEK 7: Check whether the certificate was revoked
        cursor.execute(
            """
            SELECT reason, revoked_at
            FROM revoked_certificates
            WHERE verification_id = ?
            """,
            (verification_id,)
        )

        revoked_certificate = cursor.fetchone()

        if revoked_certificate is not None:
            reason, revoked_at = revoked_certificate

            return HTMLResponse(
                content=f"""
                <html>
                <body>
                    <h1>Certificate Revoked</h1>
                    <p><strong>Status:</strong> Revoked</p>
                    <p><strong>Name:</strong>
                    {html.escape(certificate[0])}</p>
                    <p><strong>Reason:</strong>
                    {html.escape(reason or "No reason provided")}</p>
                    <p><strong>Revoked at:</strong>
                    {html.escape(str(revoked_at))}</p>
                    <p><strong>Certificate ID:</strong>
                    {html.escape(verification_id)}</p>
                </body>
                </html>
                """
            )

        recipient_name, course, template_id, stored_signature = certificate

        certificate_data = {
            "verification_id": verification_id,
            "recipient_name": recipient_name,
            "course": course,
            "template_id": template_id
        }

        # Check certificate authenticity
        is_valid = verify_signature(
            certificate_data,
            stored_signature
        )

        if not is_valid:
            return HTMLResponse(
                content="""
                <h1>Invalid Certificate</h1>
                <p>Certificate information has been changed
                or its signature is invalid.</p>
                """,
                status_code=200
            )

        return HTMLResponse(
            content=f"""
            <html>
            <head>
                <title>Certificate Verification</title>
            </head>
            <body>
                <h1>Certificate Verified Successfully</h1>
                <p><strong>Status:</strong> Genuine</p>
                <p><strong>Name:</strong> {html.escape(recipient_name)}</p>
                <p><strong>Course:</strong> {html.escape(course)}</p>
                <p><strong>Certificate ID:</strong>
                {html.escape(verification_id)}</p>
            </body>
            </html>
            """
        )

    finally:
        connection.close()


# WEEK 7: Revoke a certificate
# API key required
@app.post("/certificates/{verification_id}/revoke")
def revoke_certificate(
    verification_id: str,
    request: RevokeCertificateRequest,
    api_key_id: int = Depends(require_api_key)
):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Check whether the certificate exists
        cursor.execute(
            """
            SELECT id
            FROM certificates
            WHERE verification_id = ?
            """,
            (verification_id,)
        )

        certificate = cursor.fetchone()

        if certificate is None:
            raise HTTPException(
                status_code=404,
                detail="Certificate not found."
            )

        # Check whether it has already been revoked
        cursor.execute(
            """
            SELECT id
            FROM revoked_certificates
            WHERE verification_id = ?
            """,
            (verification_id,)
        )

        if cursor.fetchone() is not None:
            raise HTTPException(
                status_code=409,
                detail="Certificate has already been revoked."
            )

        # Save the revocation record
        cursor.execute(
            """
            INSERT INTO revoked_certificates
            (verification_id, reason, revoked_by)
            VALUES (?, ?, ?)
            """,
            (
                verification_id,
                request.reason,
                api_key_id
            )
        )

        connection.commit()

        # Record the revocation in the audit log
        record_audit_log(
            api_key_id,
            "certificate_revoked",
            target_id=verification_id,
            details=request.reason
        )

        return {
            "message": "Certificate revoked successfully.",
            "verification_id": verification_id,
            "status": "revoked",
            "reason": request.reason
        }

    except sqlite3.IntegrityError:
        connection.rollback()
        raise HTTPException(
            status_code=409,
            detail="Certificate has already been revoked."
        )

    finally:
        connection.close()


# WEEK 6: Submit a bulk certificate generation job
# WEEK 7: API key required + audit logging
@app.post("/bulk")
def create_bulk_job(
    request: BulkDocumentRequest,
    api_key_id: int = Depends(require_api_key)
):
    records = [
        {
            "name": record.name.strip(),
            "course": record.course.strip()
        }
        for record in request.records
    ]

    # Reject names or courses containing only spaces
    if any(
        not record["name"] or not record["course"]
        for record in records
    ):
        raise HTTPException(
            status_code=422,
            detail="Every record must have a valid name and course."
        )

    try:
        job = certificate_queue.enqueue(
            generate_bulk_certificates,
            records,
            request.template_id
        )

        # Store initial progress information
        job.meta["total"] = len(records)
        job.meta["completed"] = 0
        job.meta["progress"] = 0
        job.save_meta()

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"Could not submit bulk job: {str(error)}"
        )

    # WEEK 7: Record bulk job submission
    record_audit_log(
        api_key_id,
        "bulk_job_submitted",
        target_id=job.id,
        details=f"Total certificates: {len(records)}"
    )

    return {
        "message": "Bulk certificate job submitted successfully",
        "job_id": job.id,
        "status": "queued",
        "total": len(records),
        "completed": 0,
        "progress": 0
    }


# WEEK 6: Check bulk job status and progress
# WEEK 7: API key required
@app.get("/bulk/{job_id}")
def get_bulk_job_status(
    job_id: str,
    api_key_id: int = Depends(require_api_key)
):
    try:
        job = Job.fetch(
            job_id,
            connection=redis_connection
        )

    except NoSuchJobError:
        raise HTTPException(
            status_code=404,
            detail="Bulk job not found."
        )

    status = job.get_status(refresh=True)

    if hasattr(status, "value"):
        status = status.value

    return {
        "job_id": job.id,
        "status": status,
        "total": job.meta.get("total", 0),
        "completed": job.meta.get("completed", 0),
        "progress": job.meta.get("progress", 0)
    }


# WEEK 6: Download completed bulk certificates as ZIP
# WEEK 7: API key required
@app.get("/bulk/{job_id}/download")
def download_bulk_zip(
    job_id: str,
    api_key_id: int = Depends(require_api_key)
):
    try:
        job = Job.fetch(
            job_id,
            connection=redis_connection
        )

    except NoSuchJobError:
        raise HTTPException(
            status_code=404,
            detail="Bulk job not found."
        )

    if not job.is_finished:
        raise HTTPException(
            status_code=409,
            detail="Bulk certificate generation is not finished."
        )

    zip_path = job.meta.get("zip_file")

    if not zip_path or not Path(zip_path).is_file():
        raise HTTPException(
            status_code=404,
            detail="Bulk ZIP file not found."
        )

    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        filename=f"{job_id}_certificates.zip"
    )
