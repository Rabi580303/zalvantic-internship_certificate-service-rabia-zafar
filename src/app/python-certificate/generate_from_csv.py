
import csv
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML


# Get the current project folder
BASE_DIR = Path(__file__).resolve().parent

# Locate required folders and files
CSV_FILE = BASE_DIR / "data" / "certificates.csv"
TEMPLATE_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

# Create output folder if it does not exist
OUTPUT_DIR.mkdir(exist_ok=True)


# Create safe filenames
def create_safe_filename(name):
    filename = re.sub(r"[^a-zA-Z0-9]+", "_", name)
    filename = filename.strip("_")
    return filename + ".pdf"


# Read and validate CSV data
def read_and_validate_csv(csv_file):

    valid_records = []
    errors = []

    with open(csv_file, "r", newline="", encoding="utf-8-sig") as file:

        reader = csv.DictReader(file)

        if reader.fieldnames is None or not {"name", "course"}.issubset(
            reader.fieldnames
        ):
            raise ValueError("CSV must contain 'name' and 'course' columns.")

        for row_number, row in enumerate(reader, start=2):

            name = (row.get("name") or "").strip()
            course = (row.get("course") or "").strip()

            if not name or not course:

                if not name:
                    errors.append(f"Row {row_number}: Missing name")

                if not course:
                    errors.append(f"Row {row_number}: Missing course")

            else:
                valid_records.append({
                    "name": name,
                    "course": course
                })

    return valid_records, errors


# Generate certificates
def main():

    environment = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR))
    )

    template = environment.get_template("certificate.html")

    valid_records, errors = read_and_validate_csv(CSV_FILE)

    generated_count = 0

    for record in valid_records:

        certificate_data = {
            "name": record["name"],
            "role": record["course"]
        }

        html_content = template.render(certificate_data)

        pdf_filename = create_safe_filename(record["name"])
        pdf_file = OUTPUT_DIR / pdf_filename

        HTML(
            string=html_content,
            base_url=str(TEMPLATE_DIR)
        ).write_pdf(str(pdf_file))

        generated_count += 1

        print(f"Certificate generated: {pdf_filename}")

    print("\nERROR REPORT:")

    if errors:
        for error in errors:
            print(error)
    else:
        print("No errors found.")

    print("\nFINAL SUMMARY")
    print("Valid records:", len(valid_records))
    print("Invalid records:", len(errors))
    print("PDF certificates generated:", generated_count)
    print("Output folder:", OUTPUT_DIR)


# Run the program
if __name__ == "__main__":
    main()
