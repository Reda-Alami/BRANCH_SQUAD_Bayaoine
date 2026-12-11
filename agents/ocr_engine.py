import os
import shutil

from pathlib import Path
from time import perf_counter
from statistics import mean

import pymupdf
import pytesseract

from PIL import Image, ImageOps
from pytesseract import Output


class OCREngine:

    def __init__(
        self,
        language="eng",
        dpi=300,
        psm=6,
        min_confidence=0.60
    ):

        self.language = language
        self.dpi = dpi
        self.psm = psm
        self.min_confidence = min_confidence

        # Portable Tesseract configuration
        local_tesseract = (
            Path.home()
            / ".vericlaim-ocr/bin/tesseract"
        )

        tesseract_path = (
            os.getenv("TESSERACT_CMD")
            or shutil.which("tesseract")
            or (
                str(local_tesseract)
                if local_tesseract.exists()
                else None
            )
        )

        if not tesseract_path:
            raise RuntimeError("Tesseract executable not found")

        pytesseract.pytesseract.tesseract_cmd = tesseract_path

    def preprocess(self, image):

        image = ImageOps.grayscale(image)

        image = ImageOps.autocontrast(image)

        return image

    def extract_image(self, image):

        start_time = perf_counter()

        processed_image = self.preprocess(image)

        config = f"--oem 3 --psm {self.psm}"

        data = pytesseract.image_to_data(
            processed_image,
            lang=self.language,
            config=config,
            output_type=Output.DICT,
            timeout=60
        )

        confidences = []
        words = []
        lines = {}

        for i, text in enumerate(data["text"]):

            text = text.strip()

            confidence = float(data["conf"][i])

            if not text or confidence < 0:
                continue

            normalized_confidence = confidence / 100

            confidences.append(normalized_confidence)

            words.append({
                "text": text,
                "confidence": normalized_confidence,
                "bbox": [
                    data["left"][i],
                    data["top"][i],
                    data["width"][i],
                    data["height"][i]
                ]
            })

            line_key = (
                data["page_num"][i],
                data["block_num"][i],
                data["par_num"][i],
                data["line_num"][i]
            )

            lines.setdefault(line_key, []).append(text)

        full_text = "\n".join(
            " ".join(line_words)
            for line_words in lines.values()
        )

        avg_confidence = (
            mean(confidences)
            if confidences
            else 0.0
        )

        return {
            "text": full_text,
            "confidence": round(avg_confidence, 4),
            "word_count": len(words),
            "words": words,
            "status": (
                "success"
                if full_text
                and avg_confidence >= self.min_confidence
                else "low_quality"
            ),
            "processing_time_seconds": round(
                perf_counter() - start_time,
                6
            )
        }

    def extract_page(self, file_path, page_number):

        start_time = perf_counter()

        try:

            with pymupdf.open(file_path) as document:

                if not 1 <= page_number <= len(document):
                    raise ValueError("Invalid page number")

                page = document[page_number - 1]

                pixmap = page.get_pixmap(
                    dpi=self.dpi,
                    colorspace=pymupdf.csRGB
                )

                image = Image.frombytes(
                    "RGB",
                    (pixmap.width, pixmap.height),
                    pixmap.samples
                )

                result = self.extract_image(image)

                result["page_number"] = page_number

        except Exception as error:

            result = {
                "page_number": page_number,
                "text": "",
                "confidence": 0.0,
                "word_count": 0,
                "words": [],
                "status": "extraction_failed",
                "error": str(error)
            }

        result["processing_time_seconds"] = round(
            perf_counter() - start_time,
            6
        )

        return result

    def extract_document(self, file_path, pages=None):

        start_time = perf_counter()

        with pymupdf.open(file_path) as document:
            page_count = len(document)

        selected_pages = (
            list(range(1, page_count + 1))
            if pages is None
            else pages
        )

        results = [
            self.extract_page(file_path, page_number)
            for page_number in selected_pages
        ]

        valid_pages = [
            page for page in results
            if page["status"] == "success"
        ]

        total_words = sum(
            page["word_count"]
            for page in results
        )

        confidence = (
            sum(
                page["confidence"] * page["word_count"]
                for page in results
            ) / total_words
            if total_words
            else 0.0
        )

        return {
            "filename": Path(file_path).name,
            "engine": "Tesseract",
            "language": self.language,
            "dpi": self.dpi,
            "pages": results,
            "full_text": "\n\n".join(
                page["text"]
                for page in results
            ),
            "confidence": round(confidence, 4),
            "word_count": total_words,
            "status": (
                "success"
                if results and len(valid_pages) == len(results)
                else "needs_human_review"
            ),
            "processing_time_seconds": round(
                perf_counter() - start_time,
                6
            )
        }