"""
Modul RAG — mengubah knowledge base menjadi embedding, menyimpannya ke FAISS,
melakukan semantic search, lalu menghasilkan jawaban menggunakan LLM.

Alur ini serupa dengan yang sudah dibangun di Assignment 3 (Semantic Search &
LLM Application) dan Sesi 11 (Building a Simple RAG System) — di assignment ini,
alur tersebut dibungkus menjadi fungsi yang dipanggil oleh router.py.
"""

import os
import numpy as np
import pandas as pd
import faiss
import asyncio
import time
from dotenv import load_dotenv
from ollama import Client
from langsmith import get_current_run_tree, traceable

load_dotenv()  # wajib sebelum os.getenv di bawah

KNOWLEDGE_BASE_PATH = "data/it_helpdesk_knowledge_base.csv"
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-oss:20b")

_client = Client(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))

SCORE_THRESHOLD = float(os.getenv("RAG_SCORE_THRESHOLD", "0.55"))

FALLBACK_ANSWER = (
    "Maaf, informasi tersebut tidak tersedia di knowledge base. "
    "Silakan hubungi tim People & IT Operations."
)

SYSTEM_PROMPT = f"""Kamu adalah asisten helpdesk internal tim People & IT Operations.
Tugasmu menjawab pertanyaan karyawan tentang kebijakan dan prosedur perusahaan.

Aturan:
- Jawab HANYA berdasarkan CONTEXT yang diberikan.
- Jika jawabannya tidak ada di CONTEXT, balas persis: "{FALLBACK_ANSWER}"
- Jangan mengarang angka, tanggal, atau prosedur yang tidak ada di CONTEXT.

Format: Bahasa Indonesia yang sopan, maksimal 3 kalimat, tanpa markdown."""

# 🔧 TODO: muat knowledge base dan bangun index FAISS saat aplikasi startup
# (bukan di setiap request), agar lebih efisien. Pertimbangkan menggunakan
# FastAPI startup event atau lazy-loading dengan cache sederhana.

_index = None
_df = None

def _embed(texts: list[str]) -> np.ndarray:
    """List teks -> matriks vektor (n, 768) float32 yang sudah dinormalisasi."""
    resp = _client.embed(model=EMBEDDING_MODEL, input=texts)
    vectors = np.array(resp.embeddings, dtype="float32")
    faiss.normalize_L2(vectors)  # panjang tiap vektor jadi 1
    return vectors


def build_index() -> None:
    """
    # TODO: implementasikan pembangunan index FAISS dari knowledge base CSV.
    # Referensi: starter_notebook_semantic_search.ipynb dari Assignment 3,
    # Section 1-4 (load data -> unit retrievable -> embedding -> simpan ke FAISS).
    """
    global _index, _df
    df = pd.read_csv(KNOWLEDGE_BASE_PATH)

    # 1 baris FAQ = 1 unit yang bisa di-retrieve
    df["text"] = (
        "Kategori: " + df["category"]
        + "\nPertanyaan: " + df["question"]
        + "\nJawaban: " + df["answer"]
    )
    vectors = _embed(["search_document: " + t for t in df["text"]])

    index = faiss.IndexFlatIP(vectors.shape[1])  # IP = inner product
    index.add(vectors)

    _index, _df = index, df
    print(f"[RAG] index siap: {index.ntotal} dokumen, dimensi {vectors.shape[1]}")

@traceable(run_type="retriever", name="semantic_search")  # [Assignment 5] LangSmith
def semantic_search(query: str, top_k: int = 3, timings: dict | None = None) -> list[dict]:
    """
    # TODO: implementasikan semantic search terhadap index yang sudah dibangun.
    # Referensi: starter_notebook_semantic_search.ipynb, Section 5.

    [Assignment 5] `timings` opsional: kalau diberi dict, fungsi ini mengisi
    waktu embedding & FAISS search (ms) ke dalamnya. Pemanggil lama
    (try_search.py) tidak perlu berubah.
    """
    if _index is None: 
        build_index()

    t0 = time.perf_counter()
    query_vec = _embed(["search_query: " + query])
    t1 = time.perf_counter()
    scores, ids = _index.search(query_vec, top_k)
    t2 = time.perf_counter()

    if timings is not None:
        timings["embed_ms"] = round((t1 - t0) * 1000, 1)
        timings["search_ms"] = round((t2 - t1) * 1000, 1)

    results = []
    for score, i in zip(scores[0], ids[0]):
        if i == -1:
            continue
        row = _df.iloc[i]
        results.append({
            "faq_id": int(row["faq_id"]),
            "category": row["category"],
            "question": row["question"],
            "answer": row["answer"],
            "score": float(score),
        })
    return results

def _build_context(results: list[dict]) -> str:
    return "\n\n".join(
        f"[FAQ {r['faq_id']}] {r['question']}\nJawaban: {r['answer']}"
        for r in results
    )

@traceable(
    run_type="llm",
    name="ollama_chat",
    metadata={"ls_provider": "ollama", "ls_model_name": LLM_MODEL},
)
def _call_llm(user_prompt: str):
    """[Assignment 5] Panggilan LLM dipisah ke fungsi sendiri supaya bisa
    di-trace LangSmith sebagai run tipe 'llm' lengkap dengan jumlah token."""
    response = _client.chat(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        think="low",
        options={"temperature": 0},
    )
    run = get_current_run_tree()
    if run is not None:  # None kalau tracing mati
        run.set(usage_metadata={
            "input_tokens": response.prompt_eval_count or 0,
            "output_tokens": response.eval_count or 0,
            "total_tokens": (response.prompt_eval_count or 0) + (response.eval_count or 0),
        })
    return response


@traceable(name="answer_from_knowledge_base")  # [Assignment 5] LangSmith
async def answer_from_knowledge_base(query: str, metrics: dict | None = None) -> str:
    """
    Fungsi yang dipanggil router.py ketika intent = 'faq'.
    Menjalankan semantic search, menyusun prompt dengan context hasil retrieval,
    lalu memanggil LLM untuk menghasilkan jawaban.

    # TODO: implementasikan alur lengkap: semantic_search -> build prompt
    # (Persona/Task/Context/Format, lihat Assignment 3 Section 6) -> panggil LLM.

    [Assignment 5] `metrics` opsional: kalau diberi dict, fungsi ini mengisi
    data evaluasi (waktu per tahap, hasil retrieval, token). Return value
    tetap string jawaban, jadi pemanggil lama tidak rusak.
    """
    if metrics is None:
        metrics = {}  # tetap diisi, tapi dibuang setelah fungsi selesai

    # 1) Retrieval (fungsi sync → jalanin di thread terpisah)
    results = await asyncio.to_thread(semantic_search, query, 3, metrics)
    metrics["retrieved"] = [
        {"faq_id": r["faq_id"], "score": round(r["score"], 3)} for r in results
    ]

    # 2) Lapis 1: buang yang jelas gak relevan
    if not results or results[0]["score"] < SCORE_THRESHOLD:
        metrics["passed_threshold"] = False
        return FALLBACK_ANSWER
    metrics["passed_threshold"] = True

    # 3) Susun prompt
    user_prompt = f"CONTEXT:\n{_build_context(results)}\n\nPERTANYAAN: {query}"
    metrics["prompt_chars"] = len(SYSTEM_PROMPT) + len(user_prompt)

    # 4) Generation (lapis 2 ada di SYSTEM_PROMPT)
    t0 = time.perf_counter()
    response = await asyncio.to_thread(_call_llm, user_prompt)
    metrics["llm_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    # Angka dari Ollama sendiri. Durasi dari Ollama dalam nanodetik -> ms.
    metrics["llm_load_ms"] = round((response.load_duration or 0) / 1e6, 1)
    metrics["prompt_tokens"] = response.prompt_eval_count
    metrics["completion_tokens"] = response.eval_count  # termasuk token "thinking"
    metrics["thinking_chars"] = len(response.message.thinking or "")

    return response.message.content.strip()
