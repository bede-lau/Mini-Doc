"""Read-only public showcase. Run services.api.main for the local workspace."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints, ValidationError

from packages.core.schemas.evidence import Answer
from services.demo.corpus import DOCUMENTS, GAP_QUESTION, answer_question
from services.demo.exports import report_files, source_pdf

STATIC_DIR = Path(__file__).with_name("static")
DEFAULT_QUESTION = DOCUMENTS[0].pages[0].question
MAX_BODY_BYTES = 4096


class QuestionRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.sources = {doc.filename: source_pdf(doc) for doc in DOCUMENTS}
    app.state.report_markdown, app.state.report_pdf = report_files(app.state.sources)
    yield


app = FastAPI(
    title="Mini-Doc Public Demo",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def response_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/sample")
def sample() -> dict:
    return {
        "questions": [
            {"question": page.question, "label": page.section}
            for document in DOCUMENTS
            for page in document.pages
        ] + [{"question": GAP_QUESTION, "label": "Outside the source bundle"}],
        "documents": [
            {
                "title": document.title,
                "filename": document.filename,
                "kind": document.kind,
                "pages": len(document.pages),
                "url": document.url,
            }
            for document in DOCUMENTS
        ],
        "initial_answer": answer_question(DEFAULT_QUESTION),
    }


@app.post("/api/qa", response_model=Answer)
async def ask(request: Request) -> Answer:
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Send the question as JSON.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail="Question payload is too large.")
        body.extend(chunk)
    try:
        submitted = QuestionRequest.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Enter a question between 1 and 300 characters.") from exc
    return answer_question(submitted.question)


@app.get("/sources/{filename}")
def source(request: Request, filename: str) -> Response:
    pdf = request.app.state.sources.get(filename)
    if pdf is None:
        raise HTTPException(status_code=404, detail="Sample source not found.")
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@app.get("/report.pdf")
def report_pdf(request: Request) -> Response:
    return Response(
        request.app.state.report_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="mini-doc-evidence-review.pdf"'},
    )


@app.get("/report.md")
def report_markdown(request: Request) -> Response:
    return Response(
        request.app.state.report_markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": 'attachment; filename="mini-doc-evidence-review.md"'},
    )


app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")
