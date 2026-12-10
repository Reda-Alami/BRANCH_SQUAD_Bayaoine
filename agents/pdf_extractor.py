from pathlib import Path
from time import perf_counter

import pymupdf


class PDFExtractor:

    def __init__(
        self,
        min_text_chars=20,
        max_file_size_mb=20,
        max_pages=50
    ):

        self.min_text_chars = min_text_chars
        self.max_file_size = max_file_size_mb * 1024**2
        self.max_pages = max_pages

    def validate_file(self, path):

        path = Path(path)

        if not path.is_file():
            raise ValueError("File not found")

        if path.suffix.lower() != ".pdf":
            raise ValueError("Unsupported file format")

        if path.stat().st_size == 0:
            raise ValueError("Empty file")

        if path.stat().st_size > self.max_file_size:
            raise ValueError("File size exceeds limit")

        return path

    def extract(self, file_path):

        start_time = perf_counter()

        result = {
            "filename": Path(file_path).name,
            "status": "success",
            "document_format": None,
            "page_count": 0,
            "pages": [],
            "full_text": "",
            "ocr_required": False,
            "ocr_pages": [],
            "processing_time_seconds": 0,
            "errors": []
        }

        try:

            path = self.validate_file(file_path)

            with pymupdf.open(path) as document:

                if not document.is_pdf:
                    raise ValueError("Invalid PDF format")

                if document.needs_pass:
                    raise ValueError("Password-protected PDF")

                if document.page_count == 0:
                    raise ValueError("PDF contains no pages")

                if document.page_count > self.max_pages:
                    raise ValueError("Page limit exceeded")

                result["page_count"] = document.page_count

                digital_pages = 0
                scanned_pages = 0
                text_parts = []

                for index, page in enumerate(document):

                    text = page.get_text(
                        "text",
                        sort=True
                    ).strip()

                    character_count = len(
                        "".join(text.split())
                    )

                    images = page.get_images(full=True)

                    requires_ocr = (
                        character_count < self.min_text_chars
                    )

                    if requires_ocr:

                        scanned_pages += 1

                        result["ocr_pages"].append(index + 1)

                        page_type = "ocr_required"

                    else:

                        digital_pages += 1

                        page_type = "digital"

                    if text:
                        text_parts.append(text)

                    result["pages"].append({
                        "page_number": index + 1,
                        "page_type": page_type,
                        "text": text,
                        "character_count": character_count,
                        "image_count": len(images),
                        "ocr_required": requires_ocr
                    })

                if scanned_pages == 0:

                    result["document_format"] = "digital"

                elif digital_pages == 0:

                    result["document_format"] = "scanned"

                else:

                    result["document_format"] = "mixed"

                result["ocr_required"] = scanned_pages > 0

                result["full_text"] = "\n\n".join(text_parts)

                if result["ocr_required"]:

                    result["status"] = "ocr_required"

        except Exception as error:

            result["status"] = "error"

            result["errors"].append({
                "code": (
                    "invalid_input"
                    if isinstance(error, ValueError)
                    else "extraction_failed"
                ),
                "message": str(error)
            })

        finally:

            result["processing_time_seconds"] = round(
                perf_counter() - start_time,
                6
            )

        return result