FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LITELLM_LOCAL_MODEL_COST_MAP=True
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/retail-store
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV TIKTOKEN_CACHE_DIR=/opt/tokenizers
RUN python -c "import tiktoken; tiktoken.get_encoding('o200k_base'); tiktoken.get_encoding('cl100k_base')"
RUN useradd -m -u 10001 retail && mkdir /state /app/output && chown retail /state /app/output
COPY *.py ./
COPY domains/ domains/
COPY knowledge/ knowledge/
COPY rca/ rca/
COPY tests/ tests/
USER retail
CMD ["python", "main.py"]
