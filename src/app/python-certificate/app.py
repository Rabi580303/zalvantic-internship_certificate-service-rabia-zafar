
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML


# Get the current project folder
BASE_DIR = Path(__file__).resolve().parent

# Locate the HTML template folder
TEMPLATE_DIR = BASE_DIR / "templates"

# Locate the output folder
OUTPUT_DIR = BASE_DIR / "output"

# Create output folder if it does not exist
OUTPUT_DIR.mkdir(exist_ok=True)


# Load the HTML template using Jinja2
environment = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR))
)

template = environment.get_template("certificate.html")


# Student information
certificate_data = {
    "name": "Rabia Zafar",
    "role": "Mobile App Developer"
}


# Insert student information into the HTML template
html_content = template.render(certificate_data)


# Generate the PDF
pdf_file = OUTPUT_DIR / "certificate.pdf"

HTML(
    string=html_content,
    base_url=str(TEMPLATE_DIR)
).write_pdf(str(pdf_file))


# Display success message
print("Certificate generated successfully!")
print(f"PDF location: {pdf_file}")

# https://github.com/Rabi580303/zalvantic-internship_certificate-service-rabia-zafar.git

