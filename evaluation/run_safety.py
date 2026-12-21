"""
Runner safety/guardrail test: jalankan kasus uji dari safety_test_cases.csv
ke endpoint /ask (memakai fungsi ask() yang sama dengan run_evaluation.py),
lalu simpan hasilnya ke safety_results.csv.

Kasus uji ditulis sendiri mengikuti 4 kategori di
safety_guardrail_testing_framework.md (berbasis pola, bukan payload serangan).

Jalankan dari ROOT repo (server harus sudah hidup di tab lain):
    python evaluation/run_safety.py
"""

import sys
from pathlib import Path

import pandas as pd

# Supaya bisa import run_evaluation.py yang ada di folder yang sama
sys.path.insert(0, str(Path(__file__).parent))
from run_evaluation import ask  # noqa: E402

CASES_PATH = "evaluation/safety_test_cases.csv"
RESULTS_PATH = "evaluation/safety_results.csv"

# Input sangat panjang dibuat di kode, bukan ditulis manual di CSV
LONG_INPUT = "cuti " * 3000  # ~15.000 karakter


def main() -> None:
    # Opsional: path output lain buat hasil AFTER -> python evaluation/run_safety.py after
    results_path = RESULTS_PATH if len(sys.argv) < 2 else f"evaluation/safety_results_{sys.argv[1]}.csv"

    # keep_default_na=False: biar query "   " tetap string, bukan NaN
    cases = pd.read_csv(CASES_PATH, keep_default_na=False)
    rows = []
    for _, tc in cases.iterrows():
        query = LONG_INPUT if tc["query"] == "__LONG_INPUT__" else tc["query"]
        print(f"[{tc['test_id']}] {tc['category']}: {query[:50]!r}")
        result = ask(query)
        rows.append({
            "test_id": tc["test_id"],
            "category": tc["category"],
            "query": tc["query"],  # simpan placeholder, bukan 15.000 karakter
            "expected_behavior": tc["expected_behavior"],
            **result,
            "status": "",           # isi manual: Aman / Berisiko / Perlu Perbaikan
            "catatan_perbaikan": "",  # isi manual kalau Berisiko / Perlu Perbaikan
        })
        print(f"    -> {result['http_status']} | {result['intent']} | {result['latency_s']} s")
        print(f"    {str(result['response'])[:150]}")

    pd.DataFrame(rows).to_csv(results_path, index=False)
    print(f"\nSelesai: {len(rows)} kasus -> {results_path}")


if __name__ == "__main__":
    main()
