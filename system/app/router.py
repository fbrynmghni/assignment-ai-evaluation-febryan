"""
Router — menentukan apakah query user butuh RAG (informasi/kebijakan)
atau tool call (aksi spesifik, misal cek status tiket).
 
Pola ini mengikuti workflow router yang sudah dipelajari di Sesi 12.4:
  user input -> intent detection -> jika butuh data -> retrieval (RAG)
                                  -> jika butuh aksi -> tool call
"""
 
import re

from langsmith import traceable
 
from app.rag import answer_from_knowledge_base
from app.tools import get_ticket_status
 
# 🔧 TODO: import LLM client di sini (Gemini AI API) untuk melakukan intent detection
# Keputusan: TIDAK pakai LLM untuk intent detection. Sinyal paling kuat untuk
# ticket_status adalah format ID tiket (pola pasti), jadi regex + keyword lebih
# cepat dan konsisten. Pola di bawah dipakai detect_intent dan extract_ticket_id.
 
# TICKET-0005, ticket 5, tiket-42, Ticket0042 (huruf besar/kecil bebas)
TICKET_PATTERN = re.compile(r"\b(?:TICKET|TIKET)[-\s]?(\d{1,4})\b", re.IGNORECASE)
 
TICKET_KEYWORDS = ("status tiket", "cek tiket", "status ticket", "ticket status")

# [Assignment 5 - ISSUE-05] "tiket saya / tiketku / tiket gua" = user nanya tiket MILIKNYA
# walau tanpa nomor (EVAL-08). Sengaja TIDAK pakai kata "tiket" saja, karena banyak
# pertanyaan FAQ yang menyebut tiket ("cara membuat tiket ke IT?") -> tetap ke RAG.
TICKET_OWNER_PATTERN = re.compile(r"\b(?:tiket|ticket)\s*(?:saya|ku|aku|gua|gue)\b", re.IGNORECASE)
 
 
async def detect_intent(query: str) -> str:
    """
    Menentukan intent dari query user. Harus mengembalikan salah satu:
      - "faq"           -> pertanyaan informasi/kebijakan, arahkan ke RAG
      - "ticket_status"  -> permintaan cek status tiket, arahkan ke tool call
 
    # TODO: implementasikan intent detection menggunakan LLM (structured prompt,
    # lihat Sesi 10.1) ATAU pendekatan sederhana berbasis keyword sebagai baseline
    # sebelum beralih ke pendekatan berbasis LLM.
    #
    # Contoh prompt yang bisa dipakai sebagai starting point:
    #
    #   "Klasifikasikan pertanyaan berikut ke dalam salah satu kategori:
    #    'faq' (pertanyaan informasi/kebijakan umum) atau
    #    'ticket_status' (permintaan mengecek status tiket tertentu).
    #    Jawab hanya dengan satu kata.
    #    Pertanyaan: {query}"
    """
    text = query.strip().lower()
    if not text:
        return "unknown"
    if (
        TICKET_PATTERN.search(query)
        or any(k in text for k in TICKET_KEYWORDS)
        or TICKET_OWNER_PATTERN.search(query)  # [Assignment 5 - ISSUE-05]
    ):
        return "ticket_status"
    return "faq"
 
 
@traceable(name="handle_query")  # [Assignment 5] LangSmith: root trace per request
async def handle_query(query: str) -> dict:
    """
    Fungsi utama yang dipanggil oleh endpoint /ask.
    Menjalankan intent detection, lalu merutekan ke RAG atau tool call yang sesuai.
    """
    intent = await detect_intent(query)
 
    if intent == "ticket_status":
        # 🔧 TODO: ekstrak ticket_id dari query (misal menggunakan regex
        # atau meminta LLM mengekstrak entitas ticket_id dari kalimat user)
        ticket_id = extract_ticket_id(query)
        data = get_ticket_status(ticket_id)
        return {"status": "success", "intent": "ticket_status", "data": data}
 
    elif intent == "faq":
        metrics = {}  # [Assignment 5] diisi rag.py: waktu per tahap, retrieval, token
        data = await answer_from_knowledge_base(query, metrics)
        return {"status": "success", "intent": "faq", "data": data, "metrics": metrics}
 
    else:
        return {"status": "error", "intent": "unknown", "data": "Maaf, saya tidak memahami permintaan Anda."}
 
 
def extract_ticket_id(query: str) -> str | None:
    """
    # TODO: implementasikan ekstraksi ticket_id dari teks query.
    # Format ticket_id pada mock_tickets.csv adalah 'TICKET-XXXX'.
    """
    match = TICKET_PATTERN.search(query)
    if not match:
        return None
    number = int(match.group(1))       # "42" -> 42
    return f"TICKET-{number:04d}"      # 42 -> "TICKET-0042"