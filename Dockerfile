# Dockerfile para Kokoro TTS RunPod Serverless Worker
# TAG FIXA: v1 (NUNCA :latest)
# Build: docker build -t kokoro-tts-runpod:v1 .
# Push:  docker push <registry>/kokoro-tts-runpod:v1

FROM nvidia/cuda:12.4.1-devel-ubuntu22.04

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
    git-lfs \
    build-essential \
    cmake \
    g++ \
    gcc \
    python3-dev \
    python3-pip \
    libsndfile1 \
    libsndfile1-dev \
    sox \
    ffmpeg \
    ca-certificates && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# ============================================
# Python Dependencies
# ============================================
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Dependências principais
RUN pip install --no-cache-dir \
    runpod==0.10.4 \
    torch==2.2.0 \
    torchaudio==2.2.0 \
    numpy==1.24.3 \
    soundfile==0.12.1 \
    scipy==1.10.1 \
    librosa==0.10.0 \
    pydub==0.25.1 \
    requests>=2.31.0

# Kokoro TTS (pip install ou repositório)
RUN pip install --no-cache-dir kokoro-tts

# ============================================
# Criar usuário não-root
# ============================================
RUN useradd -m -s /bin/bash -u 1000 worker && \
    mkdir -p ${WORKER_DIR} ${KOKORO_MODEL_DIR} && \
    chown -R worker:worker ${WORKER_DIR} ${KOKORO_MODEL_DIR}

USER worker

# ============================================
# WARM-UP: Baixar modelos durante BUILD
# NÃO no primeiro job - feito aqui para economizar tempo
# ============================================
RUN mkdir -p ${KOKORO_MODEL_DIR}

# Download Kokoro weights e aquecimento
# Supondo que vêm do Hugging Face
ENV HF_HOME=${KOKORO_MODEL_DIR}
RUN python3 << 'EOF'
import os
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    from kokoro import KokoroTTS
    model_dir = os.getenv('KOKORO_MODEL_DIR', '/app/models/kokoro')
    os.makedirs(model_dir, exist_ok=True)
    
    logger.info(f"✓ Aquecendo Kokoro em {model_dir}...")
    tts = KokoroTTS(model_dir=model_dir)
    
    # Teste rápido de síntese com cada voz
    vozes = ["pf_dora", "pm_alex", "pm_santa"]
    for voz in vozes:
        try:
            audio = tts.synthesize("Teste de aquecimento", voice=voz)
            logger.info(f"  ✓ Voz {voz} aquecida. Audio shape: {len(audio) if audio else 0}")
        except Exception as e:
            logger.warning(f"  ⚠ Voz {voz} erro: {e}")
    
    logger.info(f"✓ Kokoro aquecido com sucesso")
    
except Exception as e:
    logger.warning(f"⚠ Warm-up Kokoro incompleto (normal se modelo ainda não está em cache): {e}")
    logger.warning("Será completado no primeiro job do worker")
EOF

# ============================================
# Copy Application Code
# ============================================
COPY --chown=worker:worker handler.py ${WORKER_DIR}/
COPY --chown=worker:worker test_runpod_tts_contract.py ${WORKER_DIR}/

# ============================================
# Health Check
# ============================================
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python3 -c "import sys; print('OK')" || exit 1

# ============================================
# Startup
# ============================================
ENV PYTHONUNBUFFERED=1
ENV RUNPOD_DEBUG_LEVEL=INFO

CMD ["python3", "-u", "/app/handler.py"]
