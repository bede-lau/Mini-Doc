"""Public sample regression tests through the deployable entry point."""

from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfReader

from packages.core.generation.llm_adapter import ABSTAIN_TEXT
from services.demo.main import app


def test_public_answers_quote_the_cited_pdf_page():
    with TestClient(app) as client:
        sample = client.get("/api/sample").json()
        for example in sample["questions"][:-1]:
            response = client.post("/api/qa", json={"question": example["question"]})
            assert response.status_code == 200
            answer = response.json()
            assert answer["answer_type"] == "supported"
            assert len(answer["claims"]) == len(answer["citations"]) == 1

            citation = answer["citations"][0]
            hit = answer["retrieved_chunks"][0]
            assert hit["chunk_id"] == citation["chunk_id"]
            assert hit["page_start"] == citation["page"]
            pdf = PdfReader(BytesIO(client.get(hit["source_url"]).content))
            page_text = " ".join(pdf.pages[citation["page"] - 1].extract_text().split())
            assert hit["chunk_text"] == answer["claims"][0]["claim_text"]
            assert hit["chunk_text"] in page_text


def test_public_sample_abstains_with_no_claims_or_citations():
    with TestClient(app) as client:
        for question in (
            "What is the cyber insurance deductible?",
            "How often are non-privileged accounts reviewed?",
        ):
            answer = client.post("/api/qa", json={"question": question}).json()
            assert answer["answer_type"] == "insufficient_evidence"
            assert answer["answer"] == ABSTAIN_TEXT
            assert answer["claims"] == answer["citations"] == answer["retrieved_chunks"] == []


def test_public_exports_and_read_only_routes():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/").status_code == 200
        assert client.post("/api/qa", json={"question": " "}).status_code == 422
        assert client.post("/api/qa", json={"question": "x" * 4096}).status_code == 413

        pdf = client.get("/report.pdf")
        markdown = client.get("/report.md")
        assert pdf.headers["content-disposition"].startswith("attachment;")
        assert markdown.headers["content-disposition"].startswith("attachment;")
        assert pdf.content.startswith(b"%PDF")
        pdf_text = " ".join(
            " ".join(page.extract_text().split())
            for page in PdfReader(BytesIO(pdf.content)).pages
        )
        for report in (markdown.text, pdf_text):
            assert "access-review-standard.pdf" in report
            assert "incident-response-procedure.pdf" in report
            assert "Insufficient Evidence" in report
        assert client.post("/documents/upload", files={"file": b"data"}).status_code == 404
        assert client.post("/reports/generate", json={}).status_code == 404
        assert client.post("/benchmarks/run", json={}).status_code == 404
