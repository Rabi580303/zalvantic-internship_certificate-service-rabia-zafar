
import os
import json
import hmac
import hashlib
import secrets
from pathlib import Path

import qrcode


def generate_certificate_id():
    """Generate a unique random certificate ID."""
    return secrets.token_urlsafe(16)


def create_signature(certificate_data):
    """Create an HMAC-SHA256 signature for certificate data."""

    secret_key = os.environ.get("CERTIFICATE_SECRET_KEY")

    if not secret_key:
        raise RuntimeError(
            "CERTIFICATE_SECRET_KEY environment variable is not set."
        )

    data = json.dumps(
        certificate_data,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    signature = hmac.new(
        secret_key.encode("utf-8"),
        data,
        hashlib.sha256
    ).hexdigest()

    return signature


def verify_signature(certificate_data, stored_signature):
    """Check whether certificate data has been changed."""

    if not stored_signature:
        return False

    try:
        expected_signature = create_signature(certificate_data)

        return hmac.compare_digest(
            expected_signature,
            stored_signature
        )

    except RuntimeError:
        return False


def create_qr_code(verification_url, output_path):
    """Generate and save a QR code containing the verification URL."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    qr = qrcode.QRCode(
        version=1,
        box_size=10,
        border=4
    )

    qr.add_data(verification_url)
    qr.make(fit=True)

    image = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    image.save(output_path)

    return output_path
