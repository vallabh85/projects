"""FastAPI endpoints and an accessible Gradio interface sharing one model."""

import os
from functools import lru_cache
from html import escape
from pathlib import Path
from threading import Lock

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from .assistant import Assistant
from .config import load_settings
from .embeddings import MODEL, Encoder
from .language import Language
from .retrieval import Retriever

LOCK = Lock()
api = FastAPI(title="Scheme Atlas", version="0.8.0")


class Question(BaseModel):
    """Accept a short description and an optional language override."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=500)
    language: Language | None = None


@lru_cache(maxsize=1)
def service() -> Assistant:
    """Load locally built artifacts on first use."""
    cfg = load_settings()
    if cfg.embedding_model != MODEL or cfg.vector_store != "faiss":
        raise ValueError("Expected FAISS and multilingual E5")
    path = cfg.data_dir / "chunks" / "words-128-overlap-12.jsonl"
    return Assistant(cfg, Retriever(path, Path("artifacts") / path.stem,
                                    Encoder(cfg.device)))


@api.exception_handler(RequestValidationError)
async def bad_request(request, exc) -> JSONResponse:
    """Do not echo potentially sensitive inputs in validation failures."""
    return JSONResponse({"detail": "Invalid question or language"}, status_code=422)


@api.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    """Open the browser interface."""
    return RedirectResponse("/ui/")


@api.get("/health")
def health() -> dict:
    """Lightweight liveness signal. Model loading happens separately."""
    return {"alive": True, "loaded": bool(service.cache_info().currsize)}


@api.post("/ask")
def ask(question: Question) -> dict:
    """Run inference without persisting the user profile."""
    try:
        with LOCK:
            return service().answer(question.query, question.language)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Search unavailable. Check the local index.") from exc


def display(query: str, language: str) -> str:
    """Render escaped excerpts with official links and traceable evidence IDs."""
    if not query or not query.strip() or len(query.strip()) > 500:
        return "<p>Enter a question of 1–500 characters.</p>"
    try:
        result = ask(Question(query=query, language=None if language == "auto" else language))
    except HTTPException:
        return "<p>Search unavailable. Check the index and model.</p>"
    parts = [f"<p><strong>{escape(result['notice'])}</strong></p>"]
    if result["message"]:
        parts.append(f"<h3>{escape(result['message'])}</h3>")
    for card in result["matches"]:
        parts.append(f"<hr><h2>{escape(card['name'])}</h2>")
        parts.append(f"<p>{escape(', '.join(card['states']))} · "
                     f"{escape(card['status'])}</p>")
        parts.append(f"<p>{escape(card['why'])}</p>")
        for claim in card["claims"]:
            parts.append(
                f"<p><b>{escape(claim['label'])}</b> · {escape(claim['text'])} "
                f"<a href='{escape(claim['url'])}' target='_blank' rel='noopener noreferrer'>"
                f"[{claim['chunk_id'][:8]} ↗]</a></p>"
                f"<small>{escape(' · '.join(claim['locators']))}"
                f" · {escape(claim['collected'])}</small>"
            )
            if claim["text"] != claim["quote"]:
                parts.append(f"<blockquote>{escape(claim['quote'])}</blockquote>")
        if card["document_note"]:
            parts.append(f"<p>{escape(card['document_note'])}</p>")
    parts.append("<p><a href='https://www.myscheme.gov.in/' target='_blank' "
                 "rel='noopener noreferrer'>myScheme ↗</a></p>")
    return "".join(parts)


with gr.Blocks(title="Scheme Atlas", analytics_enabled=False) as ui:
    gr.Markdown("# Scheme Atlas\nSearch government scheme excerpts · हिन्दी · తెలుగు")
    gr.Markdown("**Research demo** · Mostly Maharashtra scholarships and three Telangana "
                "schemes. Use fictional examples. Do not enter names, IDs or bank details.")
    with gr.Row():
        query = gr.Textbox(label="Your situation · आपका सवाल · మీ ప్రశ్న", lines=3,
                           placeholder="I am a farmer in Telangana. Is there life insurance?",
                           scale=3)
        language = gr.Dropdown(
            [("Automatic", "auto"), ("English", "en"), ("हिन्दी", "hi"), ("తెలుగు", "te")],
            label="Answer language", value="auto",
        )
    submit = gr.Button("Find schemes · खोजें · వెతకండి", variant="primary")
    gr.Examples([
        ["తెలంగాణలో రైతులకు బీమా పథకం ఉందా?"],
        ["महाराष्ट्र में दिव्यांग छात्रों के लिए छात्रवृत्ति है?"],
        ["How can a low-income family in Telangana get help with electricity bills?"],
    ], inputs=[query], cache_examples=False)
    output = gr.HTML()
    submit.click(display, [query, language], output)
    query.submit(display, [query, language], output)

app = gr.mount_gradio_app(api, ui, path="/ui", show_error=False)
