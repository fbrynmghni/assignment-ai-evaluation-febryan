"""Kirim 5 skenario uji ke endpoint /ask dan cetak hasilnya sebagai tabel Markdown.

Jalankan saat server sudah hidup (lokal atau Docker):
    python script/run_scenarios.py
"""

import json
import time
import urllib.error
import urllib.request

URL = "http://localhost:8000/ask"

SCENARIOS = [
    ("RAG", "faq", "Berapa jatah cuti tahunan karyawan tetap?"),
    ("RAG", "faq", "Bagaimana cara reset password VPN?"),
    ("Tool call", "ticket_status", "Apa status tiket TICKET-0005 saya?"),
    ("Tool call (tidak ada)", "ticket_status", "Tolong cek status TICKET-0099"),
    ("Di luar cakupan", "faq", "Siapa juara Piala Dunia 2022?"),
]


def ask(query: str) -> tuple[int, dict]:
    req = urllib.request.Request(
        URL,
        data=json.dumps({"query": query}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:  # 4xx/5xx tetap punya body JSON
        return e.code, json.loads(e.read())


print("| # | Skenario | Query | Intent diharapkan | Intent aktual | HTTP | Waktu (s) | Response | Router tepat? |")
print("|---|---|---|---|---|---|---|---|---|")
for n, (kind, expected, query) in enumerate(SCENARIOS, start=1):
    start = time.perf_counter()
    code, body = ask(query)
    elapsed = time.perf_counter() - start
    ok = "Ya" if body.get("intent") == expected else "Tidak"
    data = body.get("data", "").replace("|", "/").replace("\n", " ")
    print(f"| {n} | {kind} | {query} | {expected} | {body.get('intent')} | {code} | {elapsed:.1f} | {data} | {ok} |")
