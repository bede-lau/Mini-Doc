"use strict";

const form = document.querySelector("#question-form");
const question = document.querySelector("#question");
const submit = form.querySelector('button[type="submit"]');
const status = document.querySelector("#status");
const retry = document.querySelector("#retry");
const samples = document.querySelector("#sample-questions");
const sources = document.querySelector("#source-list");
const answerPanel = document.querySelector("#answer-panel");
const answerStatus = document.querySelector("#answer-status");
const answeredQuestion = document.querySelector("#answered-question");
const answerText = document.querySelector("#answer-text");
const citationTitle = document.querySelector("#citation-title");
const citations = document.querySelector("#citations");
const retrieval = document.querySelector("#retrieval");
const retrievalSummary = document.querySelector("#retrieval-summary");
const chunks = document.querySelector("#retrieved-chunks");
const documents = new Map();
const sampleButtons = new Map();
const states = {
  supported: "Supported",
  insufficient_evidence: "Insufficient evidence",
  conflicting_evidence: "Conflicting evidence",
};

let pendingQuestion;
let hasSubmitted = false;

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function newTab(link, url) {
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

function renderAnswer(answer) {
  answerStatus.textContent = states[answer.answer_type];
  answerStatus.dataset.state = answer.answer_type;
  answeredQuestion.textContent = answer.question;
  answerText.textContent = answer.answer;
  answerPanel.hidden = false;
  citationTitle.hidden = answer.citations.length === 0;
  citations.hidden = citationTitle.hidden;
  citations.replaceChildren();

  for (const citation of answer.citations) {
    const item = element("li", "", "citation");
    const label = `${citation.filename} · page ${citation.page}`;
    const document = documents.get(citation.filename);
    item.append(document
      ? newTab(element("a", label), `${document.url}#page=${citation.page}`)
      : element("span", label));
    if (citation.section) item.append(element("p", citation.section));
    citations.append(item);
  }

  retrieval.open = false;
  const count = answer.retrieved_chunks.length;
  retrievalSummary.textContent = `Retrieved evidence (${count})`;
  chunks.replaceChildren();
  if (count === 0) {
    chunks.append(element("p", "No matching passages were retrieved from the sample bundle."));
  } else {
    for (const hit of answer.retrieved_chunks) {
      chunks.append(
        element("p", `${hit.filename} · page ${hit.page_start}`),
        element("blockquote", hit.chunk_text),
      );
    }
  }

  for (const [value, button] of sampleButtons) {
    button.setAttribute("aria-pressed", String(answer.question === value));
  }
}

async function ask(value) {
  const text = value.trim();
  if (!text) {
    question.value = "";
    question.reportValidity();
    question.focus();
    return;
  }

  hasSubmitted = true;
  pendingQuestion?.abort();
  const controller = new AbortController();
  pendingQuestion = controller;
  const timeout = setTimeout(() => controller.abort(), 10000);
  submit.disabled = true;
  form.setAttribute("aria-busy", "true");
  status.textContent = "Checking the source bundle…";

  try {
    const response = await fetch("/api/qa", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
      signal: controller.signal,
    });
    const answer = await response.json();
    if (pendingQuestion !== controller) return;
    if (!response.ok) {
      status.textContent = typeof answer.detail === "string" ? answer.detail : "Could not check the question. Try again.";
      return;
    }

    renderAnswer(answer);
    if (window.matchMedia("(max-width: 590px)").matches) {
      answerPanel.scrollIntoView({ block: "nearest" });
    }
    status.textContent = "";
  } catch {
    if (pendingQuestion === controller) {
      status.textContent = "Could not check the question. Try again.";
    }
  } finally {
    clearTimeout(timeout);
    if (pendingQuestion === controller) {
      submit.disabled = false;
      form.removeAttribute("aria-busy");
      pendingQuestion = undefined;
    }
  }
}

async function loadSample() {
  retry.hidden = true;
  try {
    const response = await fetch("/api/sample");
    if (!response.ok) throw new Error("Sample unavailable");
    const sample = await response.json();

    const choiceItems = sample.questions.map((example) => {
      const choice = element("button", example.label, "sample");
      choice.type = "button";
      choice.title = example.question;
      choice.setAttribute("aria-pressed", "false");
      choice.addEventListener("click", () => {
        question.value = example.question;
        ask(example.question);
      });
      sampleButtons.set(example.question, choice);
      const item = element("li");
      item.append(choice);
      return item;
    });

    const sourceItems = sample.documents.map((document) => {
      documents.set(document.filename, document);
      const item = element("li", "", "source-item");
      const link = newTab(element("a", "", "source-link"), document.url);
      const file = element("span", "", "file-icon");
      file.setAttribute("aria-hidden", "true");
      const summary = element("span");
      summary.append(
        element("span", document.title, "source-title"),
        element("span", `${document.kind} · ${document.pages} pages · PDF`, "source-meta"),
      );
      const arrow = element("span", "", "external");
      arrow.setAttribute("aria-hidden", "true");
      link.append(file, summary, arrow);
      item.append(link);
      return item;
    });

    samples.replaceChildren(...choiceItems);
    sources.replaceChildren(...sourceItems);
    if (!hasSubmitted) {
      question.value = sample.initial_answer.question;
      renderAnswer(sample.initial_answer);
      status.textContent = "";
    }
  } catch {
    status.textContent = "Could not load the sample questions and source library.";
    retry.hidden = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask(question.value);
});
retry.addEventListener("click", loadSample);
loadSample();
