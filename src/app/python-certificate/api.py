
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

# Locate project folders
BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

# Create output folder if needed
OUTPUT_DIR.mkdir(exist_ok=True)

# Create FastAPI application
app = FastAPI(title="Certificate Generator API")

# Define and validate incoming data
class DocumentRequest(BaseModel):
    name: str = Field(min_length=1)
    course: str = Field(min_length=1)


# Create PDF when API receives a request
@app.post("/documents")
def create_document(request: DocumentRequest):

    environment = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR))
    )

    template = environment.get_template("certificate.html")

    html_content = template.render(
        name=request.name.strip(),
        role=request.course.strip()
    )

    safe_name = "".join(
        character if character.isalnum() else "_"
        for character in request.name
    ).strip("_")

    pdf_file = OUTPUT_DIR / f"{safe_name}.pdf"

    HTML(
        string=html_content,
        base_url=str(TEMPLATE_DIR)
    ).write_pdf(str(pdf_file))

    return FileResponse(
        path=pdf_file,
        media_type="application/pdf",
        filename=pdf_file.name
    )
