FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 80

# Symlink python → python3 for compatibility with command: ["python", ...]
RUN ln -s /usr/local/bin/python3 /usr/local/bin/python || true

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80"]
