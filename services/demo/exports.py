"""Render the public source bundle and its evidence review in memory."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from packages.core.reporting.pdf_renderer import render_report_pdf
from packages.core.reporting.renderer import render_report
from packages.core.schemas.report import (
    Report,
    ReportConfig,
    ReportFact,
    ReportFinding,
    ReportMissingItem,
    ReportSection,
)
from services.demo.corpus import DOCUMENTS, GAP_QUESTION, SETTINGS, Document, answer_question


def source_pdf(document: Document) -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4, invariant=True)
    pdf.setTitle(document.title)
    pdf.setAuthor("Mini-Doc sample corpus")
    width, height = A4
    left = 54
    text_style = ParagraphStyle("Source", fontName="Helvetica", fontSize=13, leading=20)
    for number, page in enumerate(document.pages, 1):
        pdf.setFillColor(colors.HexColor("#08614f"))
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(left, height - 70, "MINI-DOC  /  SYNTHETIC SAMPLE")
        pdf.setFillColor(colors.HexColor("#17221f"))
        pdf.setFont("Helvetica-Bold", 24)
        pdf.drawString(left, height - 118, document.title)
        pdf.setStrokeColor(colors.HexColor("#cad6d0"))
        pdf.line(left, height - 141, width - left, height - 141)
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(left, height - 180, page.section)
        passage = Paragraph(escape(page.text), text_style)
        _, passage_height = passage.wrap(width - 2 * left, height)
        passage.drawOn(pdf, left, height - 202 - passage_height)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(left, 54, document.filename)
        pdf.drawRightString(width - left, 54, f"{number} / {len(document.pages)}")
        pdf.showPage()
    pdf.save()
    return output.getvalue()


def report_data(source_files: dict[str, bytes]) -> Report:
    inventory = [
        {
            "Document": document.filename,
            "Type": document.kind,
            "Pages": len(document.pages),
            "SHA256": sha256(source_files[document.filename]).hexdigest(),
        }
        for document in DOCUMENTS
    ]
    questions = [page.question for document in DOCUMENTS for page in document.pages]
    answers = [answer_question(question) for question in (*questions, GAP_QUESTION)]
    findings = []
    facts = []
    missing = []
    rows = []
    retrieval_log = []

    for index, answer in enumerate(answers, 1):
        finding_id = f"F-{index:03d}"
        retrieval_log.append(
            {
                "section": answer.question,
                "top_chunks": [
                    {
                        "chunk_id": hit.chunk_id,
                        "filename": hit.filename,
                        "page": hit.page_start,
                        "score": hit.score,
                    }
                    for hit in answer.retrieved_chunks
                ],
            }
        )
        if answer.answer_type == "insufficient_evidence":
            findings.append(
                ReportFinding(
                    finding_id=finding_id,
                    title=answer.question,
                    status="Insufficient Evidence",
                    claim=answer.answer,
                    evidence="",
                    source_filename="",
                )
            )
            missing.append(
                ReportMissingItem(
                    missing_item=answer.question,
                    why_it_matters="The sample bundle contains no insurance policy.",
                    required_source="An insurance policy including the deductible schedule.",
                )
            )
            continue

        claim = answer.claims[0]
        citation = claim.citations[0]
        passage = answer.retrieved_chunks[0]
        findings.append(
            ReportFinding(
                finding_id=finding_id,
                title=answer.question,
                claim=claim.claim_text,
                evidence=passage.chunk_text,
                source_filename=citation.filename,
                page=citation.page,
                section=citation.section,
            )
        )
        facts.append(
            ReportFact(
                fact_id=finding_id,
                fact=claim.claim_text,
                source=citation.filename,
                page=citation.page,
                evidence_quote=passage.chunk_text,
                confidence=passage.score,
            )
        )
        rows.append(
            {
                "Claim ID": finding_id,
                "Claim": claim.claim_text,
                "Evidence quote": passage.chunk_text,
                "Source document": citation.filename,
                "Page": citation.page,
                "Section": citation.section,
                "Support level": "direct",
                "Confidence": passage.score,
            }
        )

    return Report(
        report_id="CIR-SAMPLE-01",
        prepared_for="Mini-Doc public showcase",
        prepared_date=datetime.now(UTC).date().isoformat(),
        document_bundle="Access and incident response",
        documents=inventory,
        executive_summary=ReportSection(
            title="Executive Summary",
            bullets=[
                f"Documents reviewed: {len(inventory)} synthetic policies.",
                f"Questions reviewed: {len(answers)}. Cited findings: {len(facts)}. Abstentions: {len(missing)}.",
            ],
        ),
        scope=ReportSection(
            title="Scope and Limitations",
            bullets=[
                "Each reviewed passage is reproduced on the cited page of a fictional source PDF.",
                "The hosted demo uses a fixed question index with a small set of supported phrasings.",
                "A retrieval score of 1.0 represents an exact match to an indexed question.",
                "Conflict detection was outside the scope of this sample review.",
            ],
        ),
        inventory=ReportSection(
            title="Document Inventory",
            table_columns=["Document", "Type", "Pages", "SHA256"],
            table_rows=inventory,
        ),
        findings=findings,
        facts=facts,
        missing=missing,
        evidence_table_rows=rows,
        retrieval_log=retrieval_log,
        benchmark_summary="The public sample bundle is separate from the full local benchmark.",
        config=ReportConfig(
            parser="curated one-page passages",
            embedding_model="none",
            vector_db="none (in-memory question index)",
            retrieval_top_k=SETTINGS.top_k,
            reranking="none",
        ),
    )


def report_files(source_files: dict[str, bytes]) -> tuple[str, bytes]:
    report = report_data(source_files)
    with TemporaryDirectory(prefix="mini-doc-sample-") as folder:
        pdf_path = render_report_pdf(report, Path(folder) / "report.pdf")
        return render_report(report), pdf_path.read_bytes()
