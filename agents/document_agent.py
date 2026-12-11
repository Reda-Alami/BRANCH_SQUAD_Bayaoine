from pathlib import Path
from time import perf_counter

from agents.pdf_extractor import PDFExtractor
from agents.ocr_engine import OCREngine
from agents.document_classifier import DocumentClassifier
from agents.information_extractor import InformationExtractor
from agents.evidence_builder import EvidenceBuilder
from agents.text_evidence_adapter import TextEvidenceAdapter


class DocumentAgent:

    def __init__(self, language="eng"):

        self.pdf_extractor = PDFExtractor()
        self.classifier = DocumentClassifier()
        self.information_extractor = InformationExtractor()
        self.evidence_builder = EvidenceBuilder()
        self.text_adapter = TextEvidenceAdapter()

        self.language = language
        self.ocr_engine = None

    def get_ocr_engine(self):

        if self.ocr_engine is None:

            self.ocr_engine = OCREngine(
                language=self.language,
                dpi=300,
                psm=6,
                min_confidence=0.60
            )

        return self.ocr_engine

    def process(
        self,
        file_path,
        expected_claim_id,
        expected_policy_id
    ):

        start_time = perf_counter()

        path = Path(file_path)

        # TXT format routing
        if path.suffix.lower() == ".txt":

            return self.text_adapter.process(
                file_path=path,
                expected_claim_id=expected_claim_id,
                expected_policy_id=expected_policy_id
            )

        result = {
            "agent": "document_agent",
            "claim_id": expected_claim_id,
            "filename": path.name,
            "status": "needs_human_review",
            "document_format": None,
            "document_type": None,
            "extraction_method": None,
            "ocr_confidence": None,
            "ownership_verified": False,
            "fields": {},
            "evidences": [],
            "consistency": {
                "status": "ambiguous",
                "issues": []
            },
            "errors": [],
            "processing_time_seconds": 0
        }

        try:

            # STEP 1: PDF validation and extraction

            pdf_result = self.pdf_extractor.extract(path)

            result["document_format"] = (
                pdf_result["document_format"]
            )

            if pdf_result["status"] == "error":

                result["errors"] = pdf_result["errors"]

                result["consistency"]["issues"].append(
                    "invalid_or_unreadable_document"
                )

                return result

            if pdf_result["page_count"] != 1:

                result["consistency"]["issues"].append(
                    "multipage_document_requires_review"
                )

                return result

            # STEP 2: OCR when required

            if pdf_result["ocr_required"]:

                engine = self.get_ocr_engine()

                ocr_result = engine.extract_document(
                    path,
                    pages=pdf_result["ocr_pages"]
                )

                text = ocr_result["full_text"]

                result["extraction_method"] = "ocr"

                result["ocr_confidence"] = (
                    ocr_result["confidence"]
                )

                if ocr_result["status"] != "success":

                    result["consistency"]["issues"].append(
                        "low_quality_or_failed_ocr"
                    )

                    return result

            else:

                text = pdf_result["full_text"]

                result["extraction_method"] = "digital_pdf"

            # STEP 3: Text validation

            if not text.strip():

                result["consistency"]["issues"].append(
                    "empty_extracted_text"
                )

                return result

            # STEP 4: Document classification

            classification = self.classifier.classify(text)

            document_type = classification["document_type"]

            result["document_type"] = document_type

            result["classification"] = classification

            if document_type == "unknown":

                result["consistency"]["issues"].append(
                    "unknown_document_type"
                )

                return result

            # STEP 5: Information extraction

            extraction = self.information_extractor.extract(
                text,
                document_type
            )

            result["fields"] = extraction["fields"]

            result["validation"] = {
                "missing_fields":
                    extraction["missing_fields"],
                "invalid_fields":
                    extraction["invalid_fields"],
                "contradictions":
                    extraction["contradictions"]
            }

            # STEP 6: Evidence generation

            evidence_result = self.evidence_builder.build(
                extraction_result=extraction,
                file_path=path,
                expected_claim_id=expected_claim_id,
                expected_policy_id=expected_policy_id,
                page_number=1,
                extraction_method=result["extraction_method"],
                ocr_confidence=result["ocr_confidence"]
            )

            result["evidences"] = evidence_result["evidences"]

            result["consistency"] = evidence_result["consistency"]

            result["ownership_verified"] = (
                evidence_result["ownership_verified"]
            )

            result["status"] = evidence_result["status"]

        except Exception as error:

            result["status"] = "needs_human_review"

            result["evidences"] = []

            result["errors"].append({
                "code": "extraction_failed",
                "message": str(error)
            })

            result["consistency"]["status"] = "ambiguous"

            result["consistency"]["issues"].append(
                "document_processing_failed"
            )

        finally:

            result["processing_time_seconds"] = round(
                perf_counter() - start_time,
                6
            )

        return result
