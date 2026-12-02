"""Fixed synthetic source bundle for the public Mini-Doc showcase."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from packages.core.config import Settings
from packages.core.generation.qa import qa
from packages.core.schemas.evidence import Answer, RetrievalHit

SETTINGS = Settings(force_offline=True, abstention_threshold=0.35, top_k=1)
GAP_QUESTION = "What is the cyber insurance deductible?"


@dataclass(frozen=True)
class Page:
    section: str
    text: str
    question: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Document:
    filename: str
    title: str
    kind: str
    pages: tuple[Page, ...]

    @property
    def url(self) -> str:
        return f"/sources/{self.filename}"


DOCUMENTS = (
    Document(
        filename="access-review-standard.pdf",
        title="Access Review Standard",
        kind="Internal standard",
        pages=(
            Page(
                section="Privileged account reviews",
                text="Privileged accounts are reviewed every 90 days by the Identity and Access team.",
                question="How often are privileged accounts reviewed?",
                aliases=(
                    "How frequently are privileged accounts reviewed?",
                    "What is the privileged account review cadence?",
                    "What is the review frequency for privileged accounts?",
                    "How often is privileged access reviewed?",
                ),
            ),
            Page(
                section="Emergency access",
                text="The on-call security lead approves emergency access before credentials are issued.",
                question="Who approves emergency access?",
                aliases=("Who approves emergency credentials?", "Who can approve emergency access?"),
            ),
        ),
    ),
    Document(
        filename="incident-response-procedure.pdf",
        title="Incident Response Procedure",
        kind="Internal procedure",
        pages=(
            Page(
                section="Critical incident escalation",
                text="Critical incidents must be escalated to the duty officer within 30 minutes of discovery.",
                question="When must critical incidents be escalated?",
                aliases=(
                    "How quickly must critical incidents be escalated?",
                    "What is the escalation deadline for critical incidents?",
                    "What is the critical incident escalation deadline?",
                ),
            ),
            Page(
                section="Incident record retention",
                text="Incident records are retained for 24 months from the date the incident is closed.",
                question="How long are incident records retained?",
                aliases=("What is the incident record retention period?",),
            ),
        ),
    ),
)


def _normalized(question: str) -> str:
    return " ".join(re.findall(r"\w+", question.casefold()))


class SampleRetriever:
    """Look up supported question forms in a bounded, one-passage-per-page index."""

    def __init__(self) -> None:
        self._index: dict[str, RetrievalHit] = {}
        for document in DOCUMENTS:
            for number, page in enumerate(document.pages, start=1):
                document_id = document.filename.removesuffix(".pdf")
                hit = RetrievalHit(
                    chunk_id=f"{document_id}-p{number}",
                    document_id=document_id,
                    filename=document.filename,
                    page_start=number,
                    page_end=number,
                    section=page.section,
                    chunk_text=page.text,
                    parser="curated",
                    score=1.0,
                    source_url=document.url,
                )
                for question in (page.question, *page.aliases):
                    self._index[_normalized(question)] = hit

    def retrieve(self, question: str, *, top_k: int, filters: dict | None = None) -> list[RetrievalHit]:
        hit = self._index.get(_normalized(question))
        return [hit] if hit is not None else []


@lru_cache(maxsize=1)
def _retriever() -> SampleRetriever:
    return SampleRetriever()


def answer_question(question: str) -> Answer:
    return qa(question, _retriever(), settings=SETTINGS)
