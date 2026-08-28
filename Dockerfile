# Dockerfile para Kokoro TTS RunPod Serverless Worker
# TAG FIXA: v1 (NUNCA :latest)
# Build: docker build -t kokoro-tts-runpod:v1 .
# Push:  docker push <registry>/kokoro-tts-runpod:v1

FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime

# ============================================
# Build Arguments & Environment
# ============================================
ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    DEBIAN_FRONTEND=noninteractive \
    SHELL=/bin/bash \
    LD_LIBRARY_PATH=$LD_LIBRARY_PATH:/usr/lib/x86_64-linux-gnu

ARG KOKORO_MODEL_DIR=/app/models/kokoro
ENV KOKORO_MODEL_DIR=${KOKORO_MODEL_DIR}
ENV WORKER_DIR=/app

WORKDIR ${WORKER_DIR}

# ============================================
# System Dependencies
# ============================================
RUN apt-get update --fix-missing && \
    apt-get install -y --no-install-recommends \
    wget \
    curl \
    git \
    build-essential \
    cmake \
    g++ \
    gcc \
    python3-dev \
    python3-pip \
    libsndfile1 \
    libsndfile1-dev \
    ffmpeg \
    espeak-ng \
    ca-certificates && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# ============================================
# Python Dependencies
# ============================================
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Copy requirements first
COPY requirements.txt ${WORKER_DIR}/

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# ============================================
# Download and Warm-up Models (Build-time)
# ============================================
COPY download_models.py ${WORKER_DIR}/
RUN python3 /app/download_models.py

# ============================================
# Copy Application Code
# ============================================
COPY handler.py ${WORKER_DIR}/
COPY test_runpod_tts_contract.py ${WORKER_DIR}/

# ============================================
# Startup
# ============================================
ENV PYTHONUNBUFFERED=1
ENV RUNPOD_DEBUG_LEVEL=INFO

CMD ["python3", "-u", "/app/handler.py"]
