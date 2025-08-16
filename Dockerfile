FROM python:3.10 AS builder

WORKDIR /app

COPY requirements.txt .

RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --default-timeout=100 --no-cache-dir -r requirements.txt

FROM python:3.10

WORKDIR /app

# Install Tesseract OCR and its dependencies
RUN apt-get update && apt-get install -y \
    libtesseract-dev \
    poppler-utils \
    tesseract-ocr \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv

ENV PATH="/opt/venv/bin:$PATH"

COPY . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
