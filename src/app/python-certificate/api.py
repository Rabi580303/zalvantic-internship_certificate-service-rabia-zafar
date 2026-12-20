
from pathlib import Path
import sqlite3
import tempfile
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from jinja2 import Environment
from weasyprint import HTML

from database.database import get_connection
from template_manager import upload_template, list_templates


# Locate project folders
BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

OUTPUT_DIR.mkdir(exist_ok=True)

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


# List all templates and their versions
@app.get("/templates")
def get_templates():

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
@app.post("/templates")
def create_template(request: TemplateUploadRequest):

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
@app.post("/documents")
def create_document(request: DocumentRequest):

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

        # Read and render the selected template
        environment = Environment()

        template = environment.from_string(
            template_path.read_text(encoding="utf-8")
        )

        html_content = template.render(
            name=request.name.strip(),
            role=request.course.strip()
        )

        safe_name = "".join(
            character if character.isalnum() else "_"
            for character in request.name.strip()
        ).strip("_") or "certificate"

        # Give every generated PDF a unique filename
        pdf_file = OUTPUT_DIR / (
            f"{safe_name}_{uuid.uuid4().hex[:8]}.pdf"
        )

        HTML(
            string=html_content,
            base_url=str(TEMPLATE_DIR)
        ).write_pdf(str(pdf_file))

        # Remember the exact template version used
        cursor.execute(
            """
            INSERT INTO certificates
            (recipient_name, course, template_id, pdf_path)
            VALUES (?, ?, ?, ?)
            """,
            (
                request.name.strip(),
                request.course.strip(),
                template_id,
                str(pdf_file)
            )
        )

        connection.commit()

        return FileResponse(
            path=pdf_file,
            media_type="application/pdf",
            filename=pdf_file.name
        )

    finally:
        connection.close()
