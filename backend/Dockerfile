FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./requirements.txt

# Use CPU-only wheels in the hosted Linux container.
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://pypi.org/simple \
    torch==2.2.2 torchaudio==2.2.2 torchvision==0.17.2

# Install all direct application dependencies from one pinned manifest.
RUN pip install --no-cache-dir -r requirements.txt

# Cache Demucs weights during image build instead of first user request.
RUN python -c "from demucs.pretrained import get_model; get_model('htdemucs')"

COPY . .

ARG PORT=7860
ENV PORT=${PORT}
EXPOSE 7860

CMD ["sh", "-c", "gunicorn Api.app:app --bind 0.0.0.0:${PORT:-7860} --timeout 300 --workers 1 --log-level info --capture-output"]
