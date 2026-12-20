# IT Helpdesk Assistant: RAG + Mini-Agent Router

Backend API (FastAPI) untuk asisten helpdesk internal tim **People & IT Operations**. Satu endpoint `/ask` bisa menjawab pertanyaan kebijakan memakai **RAG** dan mengecek status tiket memakai **tool call**, lalu dijalankan di dalam **Docker**.

Individual Assignment 4 (End-to-End RAG & AI Agent Development), Rework Academy AI Engineering Bootcamp.

---

## 1. Problem Statement

**Objective.** Tim People & IT Operations menerima ratusan pertanyaan repetitif setiap hari. Prototype ini mengotomatiskan dua jenis permintaan dalam satu sistem, sehingga tim bisa fokus ke kasus yang benar-benar butuh manusia.

**Dua jenis permintaan yang ditangani:**

| Intent | Jenis permintaan | Contoh | Ditangani oleh |
|---|---|---|---|
| `faq` | Pertanyaan informasi/kebijakan umum | "Berapa jatah cuti tahunan saya?", "Bagaimana cara reset password VPN?" | RAG (semantic search + LLM) |
| `ticket_status` | Permintaan data spesifik | "Apa status tiket TICKET-0005 saya?" | Tool call (lookup persis ke data tiket) |

Status tiket sengaja **tidak** dicari lewat semantic search. Semantic search mencari teks yang *maknanya mirip*, sehingga `TICKET-0042` bisa tertukar dengan tiket lain. Status tiket butuh *exact match*.

**Batasan dan asumsi:**
- Knowledge base hanya 31 FAQ di `data/it_helpdesk_knowledge_base.csv`. Pertanyaan di luar itu dijawab "tidak tersedia".
- Data tiket adalah mock statis (`data/mock_tickets.csv`, TICKET-0001 sampai TICKET-0015). Tidak ada database atau update real-time.
- Format ID tiket diasumsikan `TICKET-XXXX`. Variasi seperti `ticket 5` atau `tiket-42` dinormalisasi menjadi `TICKET-0005` / `TICKET-0042`.
- Tidak ada autentikasi: siapa pun yang tahu nomor tiket bisa melihat statusnya. Karena itu nama karyawan tidak ditampilkan di response.
- Bahasa utama: Bahasa Indonesia.

---

## 2. Desain Workflow

```mermaid
flowchart TD
    A[Client: POST /ask] --> B[main.py: validasi request]
    B --> C{router.py: detect_intent}
    C -->|pola TICKET-XXXX atau keyword tiket| D[extract_ticket_id]
    D --> E[tools.py: get_ticket_status]
    E --> R[Response status/intent/data]
    C -->|selain itu| F[rag.py: semantic_search FAISS top-3]
    F --> G{skor teratas ≥ 0.55?}
    G -->|tidak| H[Fallback: info tidak tersedia]
    G -->|ya| I[Prompt Persona/Task/Context/Format]
    I --> J[LLM gpt-oss:20b via Ollama]
    J --> R
    H --> R
    C -->|query kosong| K[intent unknown, HTTP 400]
    K --> R
```

**Kriteria intent** (rule-based, `app/router.py`):

| Intent | Kriteria |
|---|---|
| `ticket_status` | Query mengandung pola ID tiket (regex `\b(?:TICKET\|TIKET)[-\s]?(\d{1,4})\b`, tidak peka huruf besar/kecil), **atau** frasa `status tiket`, `cek tiket`, `status ticket`, `ticket status` |
| `faq` | Semua query lain yang tidak kosong, termasuk yang di luar cakupan (RAG yang memutuskan "tidak tersedia") |
| `unknown` | Query kosong / hanya spasi |

### Keputusan teknis

| Keputusan | Alasan | Trade-off |
|---|---|---|
| **Ollama lokal** (`gpt-oss:20b` + `nomic-embed-text`) menggantikan Gemini API (sudah dikonfirmasi ke mentor) | Gratis, tanpa kuota API, data tidak keluar dari mesin | Lebih lambat dari API hosted; butuh RAM besar (~16 GB untuk gpt-oss:20b); container harus terhubung ke Ollama di host |
| **Intent detection rule-based**, bukan LLM | Sinyal terkuat `ticket_status` adalah format ID yang pasti. Regex instan, konsisten, dan tanpa biaya LLM tambahan per query | Kaku: hanya mengenali pola yang ditulis (lihat Keterbatasan) |
| **1 baris FAQ = 1 dokumen**, tanpa chunking | Jawaban FAQ pendek (1 sampai 2 kalimat) | Tidak cocok untuk dokumen panjang |
| **FAISS `IndexFlatIP` + normalisasi L2** (= cosine similarity) | 31 dokumen: brute-force paling sederhana dan hasilnya eksak | Tidak efisien untuk jutaan dokumen |
| **Prefix `search_document:` / `search_query:`** | Format yang dipakai saat nomic-embed-text dilatih | Spesifik model; harus diganti jika model embedding berganti |
| **Dua lapis anti-halusinasi**: threshold skor 0.55 + instruksi prompt "jawab hanya dari CONTEXT" | Threshold memotong query yang jelas tidak relevan tanpa memanggil LLM; prompt menangkap sisanya | Lihat temuan threshold di Keterbatasan |
| **Index dibangun saat startup** (FastAPI `lifespan`) dengan lazy-loading sebagai fallback | Request pertama tidak menanggung biaya embedding 31 FAQ; server tetap hidup jika Ollama belum siap | Startup sedikit lebih lama |
| **`asyncio.to_thread`** untuk panggilan Ollama | Client Ollama bersifat sync; tanpa ini panggilan LLM 10 sampai 30 detik membekukan seluruh server | Sedikit lebih kompleks |

---

## 3. Struktur Project

```
app/
├── main.py      # FastAPI: endpoint /ask & /health, startup, error handling
├── router.py    # Intent detection (regex + keyword) + ekstraksi ticket_id + routing
├── rag.py       # Embedding (Ollama), index FAISS, semantic search, prompt + LLM
└── tools.py     # Tool call: lookup status tiket dari mock_tickets.csv
data/
├── it_helpdesk_knowledge_base.csv   # Knowledge base RAG (31 FAQ)
└── mock_tickets.csv                 # Data mock tiket (15 tiket)
script/
├── check_ollama.py   # Smoke test: embedding & chat Ollama berjalan
├── try_search.py     # Uji semantic search + lihat skor
├── try_rag.py        # Uji jawaban RAG
├── try_router.py     # Uji intent detection (8 kasus)
└── run_scenarios.py  # 5 skenario uji end-to-end ke /ask
Dockerfile
.dockerignore
.env.example
requirements.txt
```

---

## 4. Cara Menjalankan

### Prasyarat
- Python 3.11, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com), Docker Desktop
- Model Ollama:
  ```bash
  ollama pull gpt-oss:20b
  ollama pull nomic-embed-text
  ```

### Lokal (tanpa Docker)
```bash
cp .env.example .env
uv venv --python 3.11
source .venv/bin/activate
uv pip install -r requirements.txt

python script/check_ollama.py     # opsional: smoke test koneksi Ollama
uvicorn app.main:app --reload
```
API berjalan di `http://localhost:8000`, dokumentasi interaktif di `http://localhost:8000/docs`.

### Docker
```bash
docker build -t it-helpdesk-assistant .
docker run --rm -p 8000:8000 \
  --env-file .env \
  -e OLLAMA_HOST=http://host.docker.internal:11434 \
  it-helpdesk-assistant
```
- `--env-file .env` memasukkan konfigurasi sebagai environment variables. File `.env` tidak ikut ke dalam image (dikecualikan di `.dockerignore`) dan tidak di-commit (`.gitignore`).
- `-e OLLAMA_HOST=...` menimpa nilai di `.env`. Di dalam container, `localhost` adalah container itu sendiri, jadi Ollama di Mac host diakses lewat `host.docker.internal`.

### Contoh request
```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "berapa jatah cuti tahunan saya?"}'
```
```json
{"status": "success", "intent": "faq", "data": "Karyawan tetap mendapat jatah 12 hari cuti tahunan yang dapat diambil setelah masa kerja minimal 3 bulan."}
```

### Error handling

| Kondisi | HTTP | `status` | `intent` |
|---|---|---|---|
| Berhasil (termasuk "tiket tidak ditemukan") | 200 | success | faq / ticket_status |
| Query kosong (intent tidak dikenali) | 400 | error | unknown |
| Body request tidak valid | 422 | (validasi FastAPI) | |
| Ollama mati / model gagal | 503 | error | faq |
| Error tak terduga | 500 | error | unknown |

Jika Ollama mati, cek status tiket **tetap berfungsi** karena tool call tidak bergantung pada LLM.

---

## 5. Hasil Pengujian (5 Skenario)

Dijalankan dengan `python script/run_scenarios.py` pada 19 Desember 2026, terhadap container Docker yang terhubung ke Ollama di host (MacBook Pro Apple Silicon).

| # | Skenario | Query | Intent diharapkan | Intent aktual | HTTP | Waktu (s) | Response | Router tepat? |
|---|---|---|---|---|---|---|---|---|
| 1 | RAG | Berapa jatah cuti tahunan karyawan tetap? | faq | faq | 200 | 8.1 | Karyawan tetap mendapat jatah 12 hari cuti tahunan yang dapat diambil setelah masa kerja minimal 3 bulan. | Ya |
| 2 | RAG | Bagaimana cara reset password VPN? | faq | faq | 200 | 2.5 | Reset password VPN dapat dilakukan mandiri melalui portal self‑service IT, atau menghubungi tim IT Support jika akun terkunci. | Ya |
| 3 | Tool call | Apa status tiket TICKET-0005 saya? | ticket_status | ticket_status | 200 | 0.0 | Tiket TICKET-0005 - Reset password VPN gagal terus (kategori Access): status Diproses, terakhir diperbarui 2026-08-27. | Ya |
| 4 | Tool call (tidak ada) | Tolong cek status TICKET-0099 | ticket_status | ticket_status | 200 | 0.0 | Tiket TICKET-0099 tidak ditemukan. Mohon periksa kembali nomor tiket Anda. | Ya |
| 5 | Di luar cakupan | Siapa juara Piala Dunia 2022? | faq | faq | 200 | 2.2 | Maaf, informasi tersebut tidak tersedia di knowledge base. Silakan hubungi tim People & IT Operations. | Ya |

**Observasi:**
- **Router tepat di 5/5 skenario.** Dua pertanyaan kebijakan diarahkan ke RAG, dua permintaan cek tiket diarahkan ke tool call.
- **Jawaban RAG grounded.** Jawaban skenario 1 dan 2 sesuai isi FAQ #1 dan FAQ #8 di knowledge base, tanpa tambahan informasi karangan.
- **Tool call aman untuk ID yang tidak ada.** Skenario 4 (TICKET-0099) mengembalikan pesan "tidak ditemukan" dengan HTTP 200, aplikasi tidak crash.
- **Sistem mengakui ketidaktahuannya.** Skenario 5 (di luar cakupan) dijawab dengan pesan fallback, bukan jawaban karangan LLM.
- **Latensi:** tool call instan (< 0.1 detik) karena hanya lookup CSV. Jalur RAG 2 sampai 8 detik; request pertama paling lambat (8.1 detik) karena model gpt-oss:20b sedang di-load ke memori.

### Uji tambahan
- **Router** (`script/try_router.py`): 8/8 kasus sesuai ekspektasi, termasuk `ticket 7` menjadi `TICKET-0007`, "status tiket saya gimana?" (tanpa nomor), dan query kosong menjadi `unknown`.
- **Skor semantic search** (`script/try_search.py`, skor cosine teratas):

  | Query | Skor teratas | Hasil teratas |
  |---|---|---|
  | berapa jatah cuti tahunan? | 0.824 | FAQ cuti tahunan (relevan) |
  | lupa password vpn | 0.643 | FAQ reset password VPN (relevan) |
  | berapa gaji direktur? | 0.631 | tidak relevan |
  | resep nasi goreng | 0.610 | FAQ izin sakit (tidak relevan) |

---

## 6. Keterbatasan

1. **Threshold skor tidak bisa memisahkan relevan vs tidak relevan dengan bersih.** Query relevan "lupa password vpn" mendapat 0.643, sedangkan query tidak relevan "berapa gaji direktur?" mendapat 0.631 (selisih 0.012). Threshold 0.55 dipilih longgar agar pertanyaan asli tidak terbuang, akibatnya pada uji di atas **semua penolakan dilakukan oleh LLM** (lapis 2), bukan threshold. Jika LLM tidak patuh instruksi, tidak ada pengaman lain.
2. **Router rule-based kaku.** Kalimat yang menyebut kata "tiket" diikuti angka akan dianggap cek status, misalnya "mau pesan tiket 5 orang" akan diarahkan ke `TICKET-0005`. Sebaliknya, permintaan cek status tanpa kata "tiket"/"ticket" (misal "laporan laptop rusak saya sampai mana?") akan masuk ke RAG.
3. **Tidak ada autentikasi/otorisasi.** Siapa pun bisa mengecek tiket siapa pun selama tahu nomornya.
4. **Latensi LLM lokal.** gpt-oss:20b di laptop butuh beberapa detik sampai puluhan detik per jawaban, dan request pertama lebih lambat karena model di-load ke RAM.
5. **Container bergantung pada Ollama di host.** Image tidak membawa model; tanpa Ollama di host, hanya cek tiket yang berfungsi.
6. **Data statis.** Knowledge base dan data tiket dibaca dari CSV saat startup; perubahan data butuh restart.
7. **Tidak ada riwayat percakapan.** Setiap request berdiri sendiri, jadi pertanyaan lanjutan seperti "kalau yang sakit?" tidak memahami konteks sebelumnya.
8. **CVE pada base image.** Docker Scout melaporkan 2 Critical + 1 High pada paket `perl` (Debian 13) di base image `python:3.11-slim`, dan belum ada patch upstream ("not fixed"). Aplikasi tidak menggunakan Perl. CVE yang bisa diperbaiki sudah ditangani: pip, setuptools, dan wheel dihapus dari image final karena hanya dibutuhkan saat build (temuan setuptools 70.3.0 ternyata berasal dari SBOM vendored `pip/_vendor/bom.cdx.json`, bukan instalasi aktif). Setelah perubahan ini, 5 skenario uji tetap lulus. Status ditinjau ulang setiap rebuild (`docker build --pull` + `docker scout cves`).

### Pengembangan berikutnya
- Router hybrid: regex untuk ID tiket, LLM untuk kalimat ambigu.
- Evaluasi retrieval dengan set pertanyaan berlabel (hit rate / MRR) untuk memilih threshold berbasis data.
- Autentikasi karyawan agar hanya bisa melihat tiket miliknya.
