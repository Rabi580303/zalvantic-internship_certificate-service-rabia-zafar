
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from rq import get_current_job

from certificate_service import generate_certificate


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
ZIP_DIR = OUTPUT_DIR / "bulk_zips"

ZIP_DIR.mkdir(parents=True, exist_ok=True)


def generate_bulk_certificates(records, template_id=None):

    job = get_current_job()

    total = len(records)
    generated_files = []

    if job:
        job.meta["total"] = total
        job.meta["completed"] = 0
        job.meta["progress"] = 0
        job.save_meta()

    for index, record in enumerate(records, start=1):

        pdf_file = generate_certificate(
            name=record["name"],
            course=record["course"],
            template_id=template_id
        )

        generated_files.append(pdf_file)

        if job:
            job.meta["completed"] = index
            job.meta["progress"] = round((index / total) * 100)
            job.save_meta()

    zip_file = ZIP_DIR / f"{job.id if job else 'bulk'}_certificates.zip"

    with ZipFile(zip_file, "w", ZIP_DEFLATED) as archive:

        for pdf_file in generated_files:
            archive.write(
                pdf_file,
                arcname=Path(pdf_file).name
            )

    if job:
        job.meta["zip_file"] = str(zip_file)
        job.save_meta()

    return str(zip_file)
