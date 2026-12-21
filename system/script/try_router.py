import asyncio
from app.router import detect_intent, extract_ticket_id

CASES = [
    ("berapa jatah cuti tahunan?", "faq"),
    ("apa status tiket TICKET-0005 saya?", "ticket_status"),
    ("cek ticket-0042 dong", "ticket_status"),
    ("tiket 7 udah sampai mana?", "ticket_status"),
    ("status tiket saya gimana?", "ticket_status"),
    ("bagaimana cara membuat tiket ke IT?", "faq"),
    ("resep nasi goreng", "faq"),
    # [Assignment 5 - ISSUE-05] tiket milik user tanpa nomor -> minta nomor tiket
    ("tiket saya gimana ya?", "ticket_status"),
    ("tiketku udah diproses belum?", "ticket_status"),
    # harus TETAP faq: menyebut tiket tapi bukan nanya tiket miliknya
    ("saya mau buat tiket", "faq"),
    ("apa struktur database tiketnya?", "faq"),
    ("   ", "unknown"),
]

async def main():
    passed = 0
    for query, expected in CASES:
        got = await detect_intent(query)
        ticket_id = extract_ticket_id(query) if got == "ticket_status" else "-"
        ok = got == expected
        passed += ok
        print(f"{'OK' if ok else 'XX'}  {got:<14} {str(ticket_id):<12} | {query!r}")
    print(f"\n{passed}/{len(CASES)} sesuai ekspektasi")

asyncio.run(main())