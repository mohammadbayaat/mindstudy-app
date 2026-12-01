# ---------------------------------------------------------------
# ---------------------------------------------------------------
FROM python:3.12-slim

RUN useradd -m -u 1000 user

WORKDIR /home/user/app

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    AI_PROVIDER=mock \
    EMBEDDING_PROVIDER=none \
    DATABASE_URL=sqlite:///./mindstudy.db \
    UPLOAD_DIR=uploads

COPY --chown=user requirements.txt requirements-prod.txt ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir --only-binary=:all: -r requirements-prod.txt

COPY --chown=user . .

USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH

EXPOSE 7860

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--forwarded-allow-ips=*"]
