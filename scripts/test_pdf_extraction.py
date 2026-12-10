import json

from pathlib import Path

from agents.pdf_extractor import PDFExtractor


extractor = PDFExtractor()

root = Path("data/documents/synthetic")

for category in ["digital", "scanned"]:

    files = sorted(
        (root / category).glob("*.pdf")
    )

    sample = files[0]

    result = extractor.extract(sample)

    print("\n" + "=" * 60)
    print("EXPECTED FORMAT:", category.upper())
    print("=" * 60)

    print(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        )
    )