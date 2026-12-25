FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_READ_ONLY=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py app.py shop.sql ./
RUN python -c "import sqlite3; sqlite3.connect('shop.db').executescript(open('shop.sql', encoding='utf-8').read())" \
    && useradd --system --uid 10001 --no-create-home appuser \
    && chmod 0444 shop.db

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
