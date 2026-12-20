import asyncio
from app.rag import answer_from_knowledge_base

QUERIES = [
    "berapa jatah cuti tahunan?",
    "lupa password vpn",
    "resep nasi goreng",
    "berapa gaji direktur?",
]

async def main():
    for q in QUERIES:
        print(f"\nQ: {q}")
        print("A:", await answer_from_knowledge_base(q))

asyncio.run(main())