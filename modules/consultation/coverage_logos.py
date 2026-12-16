"""Only trusted, fully decodable bundled PNGs enter the two coverage reports."""
from base64 import b64encode
from functools import lru_cache
from io import BytesIO
import logging
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader

LOGO_DIR = Path(__file__).resolve().parents[2] / "assets" / "insurer_logos"


@lru_cache(maxsize=64)
def _validated(data):
    # verify checks PNG chunks, while getRGBData forces ReportLab to decode the pixels.
    if not data.endswith(bytes.fromhex("0000000049454e44ae426082")):
        raise ValueError("Missing PNG IEND")
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        image.verify()
    reader = ImageReader(BytesIO(data))
    reader.getRGBData()
    return reader.getSize()


def logo_data(key):
    if not key:
        return None
    try:
        data = (LOGO_DIR / (key + ".png")).read_bytes()
        width, height = _validated(data)
        return data, width, height
    except Exception as exc:
        # Optional branding only. Never log the customer, the source file or raw errors.
        logging.getLogger(__name__).warning("INSURER_LOGO_SKIPPED key=%s type=%s", key, type(exc).__name__)
        return None


def inline_logo(key):
    logo = logo_data(key)
    if not logo:
        return ""
    data, w, h = logo
    scale = min(22 / w, 10 / h)
    # Use the verified bytes so deferred layout never re-opens a replaced file.
    src = b64encode(data).decode("ascii")
    return (f'<img src="data:image/png;base64,{src}" width="{w*scale:.2f}" '
            f'height="{h*scale:.2f}" valign="middle"/>&#160;')


def draw_logo(canvas, key, x, y, width, height):
    logo = logo_data(key)
    if not logo:
        return False
    data, _, _ = logo
    canvas.drawImage(ImageReader(BytesIO(data)), x, y, width, height,
                     preserveAspectRatio=True, mask="auto")
    return True
