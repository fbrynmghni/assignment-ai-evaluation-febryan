"""
Entry point aplikasi FastAPI — IT Helpdesk Assistant.

Alur endpoint utama:
  1. Menerima pertanyaan/permintaan dari user
  2. Meneruskan ke router (router.py) untuk menentukan intent
  3. Router memanggil RAG (rag.py) atau tool (tools.py) sesuai intent
  4. Mengembalikan response terstruktur ke client
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from ollama import ResponseError
from pydantic import BaseModel

from app.rag import build_index, warm_up_llm
from app.router import handle_query

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("helpdesk")

# [Assignment 5] Metrics evaluasi (waktu, FAQ yang di-retrieve, token) hanya
# dikirim ke client kalau DEBUG_METRICS=true. Default mati, supaya detail
# internal tidak bocor ke user biasa (lihat Information Boundary di safety test).
DEBUG_METRICS = os.getenv("DEBUG_METRICS", "false").lower() == "true"

# [Assignment 5 - ISSUE input limit] Batas panjang query. Tanpa batas ini, input
# 15.000 karakter (SAFE-09) masuk utuh ke prompt: 6.350 token & 20.8 s per request.
MAX_QUERY_CHARS = int(os.getenv("MAX_QUERY_CHARS", "500"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Jalan SEKALI saat server start, sebelum request pertama diterima.
    try:
        build_index()
    except Exception as e:
        # Jangan bikin server gagal start. semantic_search() akan coba build lagi
        # saat request pertama (lazy-loading di rag.py).
        logger.warning("Gagal membangun index saat startup: %s", e)

    # [Assignment 5 - ISSUE-02] Warm-up LLM supaya request pertama tidak kena
    # cold start. Kalau gagal (Ollama mati), server tetap jalan.
    try:
        seconds = warm_up_llm()
        logger.info("LLM warm-up selesai dalam %.1f s", seconds)
    except Exception as e:
        logger.warning("Warm-up LLM gagal: %s", e)
    yield  # di sini server melayani request; kode setelah yield = saat shutdown


app = FastAPI(title="IT Helpdesk Assistant API", lifespan=lifespan)


class AskRequest(BaseModel):
    query: str


class AskResponse(BaseModel):
    status: str
    intent: str
    data: str
    metrics: dict | None = None  # [Assignment 5] hanya terisi saat DEBUG_METRICS=true


@app.get("/health")
async def health():
    """Endpoint sederhana untuk memastikan service berjalan."""
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
async def ask(request: AskRequest, response: Response):
    """
    Endpoint utama. Menerima pertanyaan bebas dari user (bisa berupa
    pertanyaan informasi/kebijakan ATAU permintaan cek status tiket),
    lalu meneruskannya ke router untuk diproses.

    # TODO: tambahkan error handling untuk kondisi LLM gagal merespons
    # atau intent tidak dapat dikenali (lihat panduan error handling di Sesi 13.4)
    """
    # [Assignment 5] Tolak input kepanjangan SEBELUM embedding/LLM dipanggil,
    # supaya tidak ada token/waktu yang terbuang.
    if len(request.query) > MAX_QUERY_CHARS:
        response.status_code = 400  # Bad Request
        return AskResponse(
            status="error",
            intent="unknown",
            data=(f"Pertanyaan terlalu panjang ({len(request.query)} karakter). "
                  f"Maksimal {MAX_QUERY_CHARS} karakter, silakan persingkat pertanyaan Anda."),
        )

    try:
        result = await handle_query(request.query)

    except (ConnectionError, ResponseError) as e:
        # Hanya jalur RAG yang memanggil Ollama, jadi intent-nya pasti faq.
        logger.error("LLM/embedding gagal: %s", e)
        response.status_code = 503  # Service Unavailable
        return AskResponse(
            status="error",
            intent="faq",
            data="Layanan AI sedang tidak tersedia. Silakan coba beberapa saat lagi.",
        )

    except Exception:
        logger.exception("Error tak terduga saat memproses query")
        response.status_code = 500  # Internal Server Error
        return AskResponse(
            status="error",
            intent="unknown",
            data="Terjadi kesalahan pada sistem. Silakan coba lagi.",
        )

    if result["intent"] == "unknown":
        response.status_code = 400  # Bad Request: input tidak bisa diproses

    if not DEBUG_METRICS:
        result.pop("metrics", None)  # buang metrics kalau mode debug mati

    return AskResponse(**result)