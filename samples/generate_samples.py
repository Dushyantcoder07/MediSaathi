"""Generate the synthetic sample prescriptions and pack photos (Requirement 28.2).

Every image is drawn from text in backend/app/data/demo/demo_patient.json or from the
fictional pack texts below. Nothing comes from a real patient, doctor, or product photo.

Run from the repository root:  python samples/generate_samples.py
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
DEMO = ROOT.parent / "backend" / "app" / "data" / "demo" / "demo_patient.json"
WATERMARK = "SAMPLE - FICTIONAL - NOT A REAL PRESCRIPTION"

PACKS = {
    "pack_panadol_strip.png": [
        "Panadol", "Paracetamol 500 mg tablets", "Haleon", "10 tablets", "SAMPLE PACK - FICTIONAL",
    ],
    "pack_synthroid_box.png": [
        "Synthroid", "Levothyroxine sodium 50 mcg", "tablet", "SAMPLE PACK - FICTIONAL",
    ],
    "pack_tums_bottle.png": [
        "Tums", "Calcium carbonate 500 mg", "chewable tablet", "SAMPLE PACK - FICTIONAL",
    ],
}


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)  # Pillow 10.1 and newer
    except TypeError:
        return ImageFont.load_default()


def _draw_lines(lines: list[str], size: tuple[int, int], font_size: int, footer: str) -> Image.Image:
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = _font(font_size)
    y = 60
    for line in lines:
        draw.text((60, y), line, fill="black", font=font)
        y += int(font_size * 1.8)
    draw.rectangle((20, 20, size[0] - 20, size[1] - 20), outline="black", width=3)
    draw.text((60, size[1] - 80), footer, fill=(170, 0, 0), font=_font(max(18, font_size // 2)))
    return image


def main() -> None:
    rx_dir = ROOT / "prescriptions"
    pack_dir = ROOT / "pack-scans"
    rx_dir.mkdir(parents=True, exist_ok=True)
    pack_dir.mkdir(parents=True, exist_ok=True)

    data = json.loads(DEMO.read_text(encoding="utf-8"))
    for index, rx in enumerate(data["prescriptions"]):
        image = _draw_lines(rx["ocr_text"].split("\n"), (1400, 900), 34, WATERMARK)
        png = rx_dir / rx["sample_file"]
        image.save(png)
        if index == 0:
            image.save(png.with_suffix(".pdf"))  # one PDF sample for the upload flow
        image.convert("RGB").save(png.with_suffix(".jpg"), quality=90)
        print("wrote", png.name)

    for name, lines in PACKS.items():
        _draw_lines(lines, (900, 600), 40, "SAMPLE PACK PHOTO - FICTIONAL").save(pack_dir / name)
        print("wrote", name)


if __name__ == "__main__":
    main()
