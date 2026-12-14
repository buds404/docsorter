"""Image clean-up before OCR, using OpenCV.

Phone photos and office scans are often small, tilted, unevenly lit or noisy. Each of
those costs OCR accuracy, so before Tesseract reads an image we:

1. convert it to grayscale,
2. upscale small images (Tesseract works best at roughly 300 DPI),
3. straighten small tilts (deskew),
4. remove speckle noise, and on unevenly lit photos even out the contrast (CLAHE)
   and binarize with an adaptive threshold, which copes with shadows better.

Large rotations (90, 180, 270 degrees) are handled separately with Tesseract's own
orientation detection, in extract.py.
"""

from __future__ import annotations

import logging

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

TARGET_LONG_SIDE = 2200  # pixels; about 300 DPI for an A4/Letter page
MAX_LONG_SIDE = 5000
MAX_DESKEW_DEGREES = 15.0


def _to_gray(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"))


def _resize(gray: np.ndarray) -> np.ndarray:
    import cv2

    height, width = gray.shape[:2]
    long_side = max(height, width)
    if long_side < TARGET_LONG_SIDE:
        scale = TARGET_LONG_SIDE / long_side
        return cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    if long_side > MAX_LONG_SIDE:
        scale = MAX_LONG_SIDE / long_side
        return cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return gray


def skew_angle(gray: np.ndarray) -> float:
    """Estimate the tilt of the text in degrees (positive = counter-clockwise).

    Projection-profile method: rotate a small copy through candidate angles and keep the
    one where the text rows line up best (the row sums vary the most). It is slower than
    a single contour fit, but much more robust on receipts and mixed layouts.
    """
    import cv2

    small = gray
    if max(gray.shape) > 900:
        scale = 900 / max(gray.shape)
        small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    height, width = ink.shape
    center = (width / 2, height / 2)

    def sharpness(angle: float) -> float:
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(ink, matrix, (width, height), flags=cv2.INTER_NEAREST)
        return float(np.var(rotated.sum(axis=1, dtype=np.float64)))

    coarse = max(np.arange(-MAX_DESKEW_DEGREES, MAX_DESKEW_DEGREES + 0.1, 1.0), key=sharpness)
    fine = max(np.arange(coarse - 1.0, coarse + 1.05, 0.1), key=sharpness)
    # The angle that straightens the image is the opposite of its tilt.
    return -round(float(fine), 1)


def _uneven_lighting(gray: np.ndarray) -> bool:
    """True when the page background varies a lot (shadows, phone photos)."""
    import cv2

    background = cv2.medianBlur(cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA), 9)
    return float(np.percentile(background, 95) - np.percentile(background, 5)) > 60


def _rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    import cv2

    height, width = gray.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        gray, matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def prepare_for_ocr(image: Image.Image) -> Image.Image:
    """Return a cleaned copy of the image that is ready for OCR."""
    import cv2

    gray = _resize(_to_gray(image))
    gray = cv2.medianBlur(gray, 3)  # remove speckle noise before measuring anything

    angle = skew_angle(gray)
    if 0.3 < abs(angle) <= MAX_DESKEW_DEGREES:
        logger.debug("Deskewing by %.1f degrees", angle)
        gray = _rotate(gray, -angle)

    if _uneven_lighting(gray):
        # Shadows or a dark corner: even out the contrast, then binarize locally.
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        gray = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 41, 15
        )
    return Image.fromarray(gray)
