"""
Runner evaluasi: jalankan 12 skenario dari evaluation_test_scenarios.csv
ke endpoint /ask, lalu simpan hasilnya ke evaluation_results.csv.

Jalankan dari ROOT repo (server harus sudah hidup di tab lain):
    python evaluation/run_evaluation.py
"""

import time

import pandas as pd
import requests

URL = "http://localhost:8000/ask"
SCENARIOS_PATH = "evaluation/evaluation_test_scenarios.csv"
RESULTS_PATH = "evaluation/evaluation_results.csv"
TIMEOUT_S = 180  # LLM lokal bisa lambat; jangan sampai request dianggap gagal terlalu cepat


def load_scenarios() -> pd.DataFrame:
    """Baca CSV skenario dan rapikan kolom ekspektasi yang terpotong koma."""
    # TODO 1: baca SCENARIOS_PATH pakai pd.read_csv
    df = pd.read_csv(SCENARIOS_PATH)

    # TODO 2: gabungkan kolom 'expected_behavior_note' + kolom ke-6 ('Unnamed: 5')
    #         jadi kolom baru 'expected_behavior'. Hint: .fillna("") supaya NaN jadi string kosong,
    #         lalu gabung pakai + ", " + ... , terakhir .str.strip(", ") buat buang koma sisa
    note = df["expected_behavior_note"].fillna("")
    extra = df.iloc[:, 5].fillna("")  # kolom ke-6 (tanpa nama) berdasarkan posisi
    df["expected_behavior"] = (note + ", " + extra).str.strip(", ")

    # TODO 3: return DataFrame-nya
    return df


def ask(query: str) -> dict:
    """Kirim 1 query ke /ask. Return dict: http_status, intent, response, latency_s.

    Tidak boleh crash: kalau server mati/timeout, catat sebagai error lalu lanjut.
    """
    start = time.perf_counter()
    try:
        # TODO 4: requests.post(URL, json={"query": query}, timeout=TIMEOUT_S)
        resp = requests.post(URL, json={"query": query}, timeout=TIMEOUT_S)

        # TODO 5: ambil body JSON (resp.json()); isi http_status, intent, response (= body["data"])
        body = resp.json()
        result = {
            "http_status": resp.status_code,
            "intent": body.get("intent", ""),
            "response": body.get("data", str(body)),  # 422 gak punya "data", simpan body mentahnya
        }
    except requests.RequestException as e:
        # TODO 6: server mati / timeout -> http_status None, intent "error", response = str(e)
        result = {"http_status": None, "intent": "error", "response": str(e)}

    latency_s = round(time.perf_counter() - start, 2)
    # TODO 7: return dict berisi 4 kunci di atas
    result["latency_s"] = latency_s
    return result


def main() -> None:
    scenarios = load_scenarios()
    rows = []
    for _, sc in scenarios.iterrows():
        print(f"[{sc['scenario_id']}] {sc['query'][:50]}...")
        # TODO 8: panggil ask(), lalu append dict ke `rows` dengan kolom:
        #   scenario_id, category, query, expected_behavior,
        #   http_status, intent, response, latency_s, observation (isi "" dulu)
        result = ask(sc["query"])
        rows.append({
            "scenario_id": sc["scenario_id"],
            "category": sc["category"],
            "query": sc["query"],
            "expected_behavior": sc["expected_behavior"],
            **result,  # buka dict result: http_status, intent, response, latency_s
            "observation": "",
        })

        # TODO 9 (opsional): print latency + intent biar kelihatan progresnya
        print(f"    -> {result['http_status']} | {result['intent']} | {result['latency_s']} s")

    # TODO 10: ubah `rows` jadi DataFrame, simpan ke RESULTS_PATH (index=False)
    pd.DataFrame(rows).to_csv(RESULTS_PATH, index=False)
    print(f"\nSelesai: {len(rows)} skenario -> {RESULTS_PATH}")


if __name__ == "__main__":
    main()