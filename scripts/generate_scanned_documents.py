import json
import random
import io

from pathlib import Path
from collections import Counter

import pymupdf

from PIL import Image, ImageFilter, ImageEnhance

SEED = 42
rng = random.Random(SEED)

ROOT = Path(__file__).resolve().parents[1]

DIGITAL_DIR = ROOT / "data/documents/synthetic/digital"

SCANNED_DIR = ROOT / "data/documents/synthetic/scanned"

GT_DIR = ROOT / "data/documents/ground_truth"

SCANNED_DIR.mkdir(parents=True, exist_ok=True)

with open(GT_DIR / "digital_ground_truth.json") as f:
    digital_ground_truth = json.load(f)

QUALITY_CONFIG = {
    "high": {
        "dpi": 200,
        "rotation": 0,
        "blur": 0,
        "contrast": 1.0,
        "jpeg_quality": 95
    },
    "medium": {
        "dpi": 150,
        "rotation": 1,
        "blur": 0.4,
        "contrast": 0.9,
        "jpeg_quality": 75
    },
    "low": {
        "dpi": 100,
        "rotation": 2,
        "blur": 0.8,
        "contrast": 0.7,
        "jpeg_quality": 50
    }
}

qualities = ["high", "medium", "low"] * 15

rng.shuffle(qualities)

scanned_ground_truth = []


def simulate_scan(source_path, output_path, quality):

    config = QUALITY_CONFIG[quality]

    with pymupdf.open(source_path) as source:

        with pymupdf.open() as scanned:

            for page in source:

                pixmap = page.get_pixmap(
                    dpi=config["dpi"],
                    colorspace=pymupdf.csRGB
                )

                image = Image.frombytes(
                    "RGB",
                    (pixmap.width, pixmap.height),
                    pixmap.samples
                )

                if config["rotation"] > 0:

                    angle = rng.uniform(
                        -config["rotation"],
                        config["rotation"]
                    )

                    image = image.rotate(
                        angle,
                        resample=Image.Resampling.BICUBIC,
                        expand=False,
                        fillcolor="white"
                    )

                if config["blur"] > 0:

                    image = image.filter(
                        ImageFilter.GaussianBlur(
                            config["blur"]
                        )
                    )

                image = ImageEnhance.Contrast(
                    image
                ).enhance(config["contrast"])

                buffer = io.BytesIO()

                image.save(
                    buffer,
                    format="JPEG",
                    quality=config["jpeg_quality"]
                )

                target_page = scanned.new_page(
                    width=page.rect.width,
                    height=page.rect.height
                )

                target_page.insert_image(
                    target_page.rect,
                    stream=buffer.getvalue()
                )

            scanned.save(
                output_path,
                garbage=4,
                deflate=True
            )


for record, quality in zip(
    digital_ground_truth,
    qualities
):

    source_path = DIGITAL_DIR / record["filename"]

    scanned_filename = (
        source_path.stem + "-scanned.pdf"
    )

    output_path = SCANNED_DIR / scanned_filename

    simulate_scan(
        source_path,
        output_path,
        quality
    )

    scanned_ground_truth.append({
        **record,
        "filename": scanned_filename,
        "source_document": record["filename"],
        "format": "scanned",
        "scan_quality": quality,
        "scan_parameters": QUALITY_CONFIG[quality]
    })

    print(f"Generated: {scanned_filename} [{quality}]")


with open(
    GT_DIR / "scanned_ground_truth.json",
    "w"
) as f:

    json.dump(
        scanned_ground_truth,
        f,
        indent=4,
        ensure_ascii=False
    )

assert len(scanned_ground_truth) == 45

print("\nScanned document generation completed!")

print("Scanned PDFs:", len(scanned_ground_truth))

print("\nQuality distribution:")

for quality, count in Counter(qualities).items():
    print(f"{quality}: {count}")

print("\nGround truth saved successfully!")