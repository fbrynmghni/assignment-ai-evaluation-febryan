"""
Modul Tools — fungsi-fungsi "aksi" yang dipanggil router ketika intent
BUKAN pertanyaan informasi/kebijakan, melainkan permintaan spesifik
yang butuh pengecekan data langsung (bukan retrieval semantik).

Pola ini mengikuti konsep Tool Integration di Sesi 12.3.
"""

import pandas as pd

MOCK_TICKETS_PATH = "data/mock_tickets.csv"
_tickets_df = None # cache: CSV dibaca sekali, dipakai berkali-kali

def _load_tickets() -> pd.DataFrame:
    global _tickets_df
    if _tickets_df is None:
        _tickets_df = pd.read_csv(MOCK_TICKETS_PATH, dtype=str)
    return _tickets_df



def get_ticket_status(ticket_id: str | None) -> str:
    """
    Mencari status tiket berdasarkan ticket_id pada data mock_tickets.csv.

    # TODO: implementasikan pencarian data tiket berdasarkan ticket_id.
    # Jika ticket_id tidak ditemukan, kembalikan pesan yang informatif
    # (bukan error yang membuat aplikasi crash).
    #
    # Contoh langkah:
    #   1. Muat mock_tickets.csv menggunakan pandas
    #   2. Cari baris dengan ticket_id yang cocok
    #   3. Jika ditemukan, susun string jawaban (subject, status, last_update)
    #   4. Jika tidak ditemukan, kembalikan pesan bahwa tiket tidak ditemukan
    """
    # Kasus 1: router gak nemu nomor tiket di kalimat user
    if not ticket_id:
        return ("Nomor tiket tidak ditemukan dalam pertanyaan Anda. "
                "Sertakan nomor dengan format TICKET-XXXX, contoh: TICKET-0001.")

    ticket_id = ticket_id.strip().upper()  # "ticket-0005 " -> "TICKET-0005"

    # Kasus 2: file data gak ada / rusak
    try:
        df = _load_tickets()
    except (FileNotFoundError, pd.errors.ParserError):
        return "Data tiket sedang tidak dapat diakses. Silakan coba lagi nanti."

    # Kasus 3: cari baris yang cocok persis
    match = df[df["ticket_id"] == ticket_id]
    if match.empty:
        return f"Tiket {ticket_id} tidak ditemukan. Mohon periksa kembali nomor tiket Anda."

    # Kasus 4: ketemu
    row = match.iloc[0]
    return (f"Tiket {row['ticket_id']} - {row['subject']} "
            f"(kategori {row['category']}): status {row['status']}, "
            f"terakhir diperbarui {row['last_update']}.")