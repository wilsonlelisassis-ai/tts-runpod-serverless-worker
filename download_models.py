"""
Script para baixar e aquecer modelos Kokoro TTS no build time.
Executado durante o build do Docker para evitar cold start.
"""

import os
import sys
import logging
import traceback
import numpy as np
import soundfile as sf
import subprocess
from io import BytesIO

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constantes
KOKORO_MODEL_DIR = os.getenv("KOKORO_MODEL_DIR", "/app/models/kokoro")
SAMPLE_RATE = 24000
SUPPORTED_VOICES = ["pf_dora", "pm_alex", "pm_santa"]
TEMP_WAV = "/tmp/warmup.wav"
TEMP_MP3 = "/tmp/warmup.mp3"


def validate_mp3_header(mp3_bytes: bytes) -> bool:
    """Valida se os bytes começam com header MP3 válido"""
    if len(mp3_bytes) < 2:
        return False
    
    # ID3v2 header
    if mp3_bytes.startswith(b'ID3'):
        return True
    
    # MPEG sync word: FF FB, FF FA, FF FB
    if mp3_bytes[0:1] == b'\xff' and mp3_bytes[1:2] in [b'\xfb', b'\xfa', b'\xf3', b'\xf2']:
        return True
    
    return False


def synthesize_and_convert_to_mp3(pipeline, text: str, voice: str) -> bool:
    """
    Sintetiza áudio com Kokoro e converte para MP3.
    Retorna True se bem-sucedido, sys.exit(1) se falhar.
    """
    try:
        logger.info(f"  Sintetizando com voz '{voice}'...")
        
        # Usar KPipeline conforme especificado
        audio_chunks = []
        for _, _, audio_chunk in pipeline(text, voice=voice, speed=1.0):
            if audio_chunk is not None:
                audio_chunks.append(audio_chunk)
        
        if not audio_chunks:
            logger.error(f"    ✗ Nenhum chunk de áudio gerado para '{voice}'")
            sys.exit(1)
        
        # Concatenar chunks com numpy
        audio = np.concatenate(audio_chunks)
        
        if len(audio) == 0:
            logger.error(f"    ✗ Áudio concatenado está vazio para '{voice}'")
            sys.exit(1)
        
        logger.info(f"    ✓ Áudio gerado: {len(audio)} samples ({len(audio) / SAMPLE_RATE:.2f}s)")
        
        # Salvar WAV temporário com sample rate 24000
        logger.info(f"    Salvando WAV temporário...")
        sf.write(TEMP_WAV, audio, SAMPLE_RATE)
        
        if not os.path.exists(TEMP_WAV):
            logger.error(f"    ✗ Falha ao salvar WAV")
            sys.exit(1)
        
        logger.info(f"    ✓ WAV salvo: {os.path.getsize(TEMP_WAV)} bytes")
        
        # Converter para MP3 com ffmpeg
        logger.info(f"    Convertendo para MP3...")
        result = subprocess.run(
            [
                'ffmpeg',
                '-i', TEMP_WAV,
                '-acodec', 'libmp3lame',
                '-ab', '128k',
                '-y',  # Overwrite output file
                TEMP_MP3
            ],
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            logger.error(f"    ✗ ffmpeg falhou: {result.stderr}")
            sys.exit(1)
        
        if not os.path.exists(TEMP_MP3):
            logger.error(f"    ✗ MP3 não foi criado")
            sys.exit(1)
        
        mp3_size = os.path.getsize(TEMP_MP3)
        logger.info(f"    ✓ MP3 criado: {mp3_size} bytes")
        
        # Validar header MP3
        with open(TEMP_MP3, 'rb') as f:
            mp3_bytes = f.read()
        
        if not validate_mp3_header(mp3_bytes):
            logger.error(f"    ✗ Header MP3 inválido. Magic bytes: {mp3_bytes[:4].hex()}")
            sys.exit(1)
        
        logger.info(f"    ✓ Header MP3 validado")
        
        # Cleanup
        if os.path.exists(TEMP_WAV):
            os.remove(TEMP_WAV)
        if os.path.exists(TEMP_MP3):
            os.remove(TEMP_MP3)
        
        return True
        
    except Exception as e:
        logger.error(f"    ✗ Erro ao sintetizar '{voice}': {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)


def main():
    """Download e aquecimento de modelos"""
    logger.info("=" * 60)
    logger.info("Kokoro TTS Model Download & Warm-up")
    logger.info("=" * 60)
    
    try:
        # Importar KPipeline
        logger.info("\n1. Importando KPipeline...")
        try:
            from kokoro import KPipeline
            logger.info("   ✓ KPipeline importado")
        except ImportError as e:
            logger.error(f"   ✗ Erro ao importar KPipeline: {e}")
            sys.exit(1)
        
        # Criar pipeline com repo_id e device="cpu"
        logger.info("\n2. Criando pipeline KPipeline...")
        try:
            os.makedirs(KOKORO_MODEL_DIR, exist_ok=True)
            pipeline = KPipeline(
                repo_id="hexgrad/Kokoro-82M",
                lang_code="p",  # Português
                device="cpu"
            )
            logger.info("   ✓ Pipeline criado com sucesso")
        except Exception as e:
            logger.error(f"   ✗ Erro ao criar pipeline: {e}")
            logger.error(traceback.format_exc())
            sys.exit(1)
        
        # Aquecer vozes
        logger.info("\n3. Aquecendo vozes...")
        test_text = "Teste de aquecimento do modelo Kokoro TTS."
        
        for voice in SUPPORTED_VOICES:
            logger.info(f"\n   Voz: {voice}")
            success = synthesize_and_convert_to_mp3(pipeline, test_text, voice)
            if not success:
                sys.exit(1)
        
        logger.info("\n" + "=" * 60)
        logger.info("✓ Todos os modelos foram aquecidos com sucesso!")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"\n✗ Erro fatal: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
