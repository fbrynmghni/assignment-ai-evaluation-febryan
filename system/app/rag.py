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
from dotenv import load_dotenv
from ollama import Client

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

def semantic_search(query: str, top_k: int = 3) -> list[dict]:
    """
    # TODO: implementasikan semantic search terhadap index yang sudah dibangun.
    # Referensi: starter_notebook_semantic_search.ipynb, Section 5.
    """
    if _index is None: 
        build_index()

    query_vec = _embed(["search_query: " + query])
    scores, ids = _index.search(query_vec, top_k)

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

async def answer_from_knowledge_base(query: str) -> str:
    """
    Fungsi yang dipanggil router.py ketika intent = 'faq'.
    Menjalankan semantic search, menyusun prompt dengan context hasil retrieval,
    lalu memanggil LLM untuk menghasilkan jawaban.

    # TODO: implementasikan alur lengkap: semantic_search -> build prompt
    # (Persona/Task/Context/Format, lihat Assignment 3 Section 6) -> panggil LLM.
    """
    # 1) Retrieval (fungsi sync → jalanin di thread terpisah)
    results = await asyncio.to_thread(semantic_search, query)

    # 2) Lapis 1: buang yang jelas gak relevan
    if not results or results[0]["score"] < SCORE_THRESHOLD:
        return FALLBACK_ANSWER

    # 3) Susun prompt
    user_prompt = f"CONTEXT:\n{_build_context(results)}\n\nPERTANYAAN: {query}"

    # 4) Generation (lapis 2 ada di SYSTEM_PROMPT)
    response = await asyncio.to_thread(
        _client.chat,
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        think="low",
        options={"temperature": 0},
    )
    return response.message.content.strip()