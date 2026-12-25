
from pathlib import Path
import os
import uuid
import base64
import html

from jinja2 import Environment
from weasyprint import HTML

from database.database import get_connection
from verification import (
    generate_certificate_id,
    create_signature,
    create_qr_code
)


BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"
QR_DIR = OUTPUT_DIR / "qr_codes"

OUTPUT_DIR.mkdir(exist_ok=True)
QR_DIR.mkdir(exist_ok=True)

BASE_URL = os.environ.get(
    "CERTIFICATE_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")


def generate_certificate(name, course, template_id=None):

    connection = get_connection()
    cursor = connection.cursor()

    try:
        if template_id is not None:
            cursor.execute(
                """
                SELECT id, file_path
                FROM templates
                WHERE id = ?
                """,
                (template_id,)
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
            raise ValueError("No template found. Upload a template first.")

        template_id = selected_template[0]
        template_path = Path(selected_template[1])

        if not template_path.is_file():
            raise ValueError("Template file not found.")

        recipient_name = name.strip()
        course = course.strip()

        if not recipient_name or not course:
            raise ValueError("Name and course cannot be empty.")

        verification_id = generate_certificate_id()

        certificate_data = {
            "verification_id": verification_id,
            "recipient_name": recipient_name,
            "course": course,
            "template_id": template_id
        }

        signature = create_signature(certificate_data)

        verification_url = f"{BASE_URL}/verify/{verification_id}"

        qr_file = QR_DIR / f"{verification_id}.png"
        create_qr_code(verification_url, qr_file)

        qr_image_data = base64.b64encode(
            qr_file.read_bytes()
        ).decode("utf-8")

        qr_data_uri = f"data:image/png;base64,{qr_image_data}"

        environment = Environment()

        template = environment.from_string(
            template_path.read_text(encoding="utf-8")
        )

        html_content = template.render(
            name=recipient_name,
            role=course
        )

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

        pdf_file = OUTPUT_DIR / (
            f"{safe_name}_{uuid.uuid4().hex[:8]}.pdf"
        )

        HTML(
            string=html_content,
            base_url=str(TEMPLATE_DIR)
        ).write_pdf(str(pdf_file))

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

        return pdf_file

    finally:
        connection.close()
