from app.rag import semantic_search

queries = [
    "berapa jatah cuti tahunan?",
    "lupa password vpn",
    "resep nasi goreng",
    "berapa gaji direktur",
]
for q in queries:
    print(f"\nQ: {q}")
    for r in semantic_search(q):
        print(f"  {r['score']:.3f} | {r['category']} | {r['question']}")