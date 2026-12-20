# Pola Sesi 14.2: FROM python -> WORKDIR -> COPY -> RUN pip -> CMD

FROM python:3.11-slim

WORKDIR /app

# Copy requirements.txt terlebih dahulu, lalu install dependencies.
# Layer ini di-cache Docker: selama requirements.txt tidak berubah,
# build berikutnya tidak perlu install ulang library.
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt \
 && pip uninstall -y setuptools wheel \
 && python -m pip uninstall -y pip

# Copy source code dan data (yang dikecualikan ada di .dockerignore)
COPY app/ ./app/
COPY data/ ./data/

# Port yang dipakai uvicorn di dalam container
EXPOSE 8000

# --host 0.0.0.0 wajib agar API bisa diakses dari luar container
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
