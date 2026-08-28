"""
Kokoro TTS RunPod Serverless Handler
Suporta vozes Kokoro pt-BR: pf_dora, pm_alex, pm_santa
Saída em MP3 base64 com duração em segundos
Erros sempre em português
"""

import os
import base64
import traceback
import logging
import sys
import subprocess
import numpy as np
import soundfile as sf
from typing import Dict, Any
from io import BytesIO

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Importações de TTS
try:
    from kokoro import KPipeline
    logger.info("✓ KPipeline importado com sucesso")
except ImportError as e:
    logger.error(f"✗ Erro ao importar KPipeline: {e}")
    sys.exit(1)

# Constantes
MODEL_DIR = os.getenv("KOKORO_MODEL_DIR", "/app/models/kokoro")
SUPPORTED_VOICES = ["pf_dora", "pm_alex", "pm_santa"]
DEFAULT_VOICE = "pm_alex"
SAMPLE_RATE = 24000  # Kokoro padrão
TEMP_WAV = "/tmp/output.wav"
TEMP_MP3 = "/tmp/output.mp3"


def validate_mp3_header(mp3_bytes: bytes) -> bool:
    """Valida se os bytes começam com header MP3 válido"""
    if len(mp3_bytes) < 2:
        return False
    
    # ID3v2 header
    if mp3_bytes.startswith(b'ID3'):
        return True
    
    # MPEG sync word: FF FB, FF FA, FF F3, FF F2
    if mp3_bytes[0:1] == b'\xff' and mp3_bytes[1:2] in [b'\xfb', b'\xfa', b'\xf3', b'\xf2']:
        return True
    
    return False


class KokoroHandler:
    def __init__(self):
        self.pipeline = None
        self.initialize_model()

    def initialize_model(self):
        """Inicializa o modelo Kokoro na memória (warm-up)"""
        try:
            logger.info(f"Carregando modelo Kokoro de {MODEL_DIR}...")
            self.pipeline = KPipeline(
                repo_id="hexgrad/Kokoro-82M",
                lang_code="p",
                device="cuda" if self._has_cuda() else "cpu"
            )
            logger.info("✓ Modelo Kokoro carregado com sucesso")
            return True
        except Exception as e:
            logger.error(f"✗ Erro ao carregar modelo: {e}")
            logger.error(traceback.format_exc())
            return False

    @staticmethod
    def _has_cuda() -> bool:
        """Verifica se CUDA está disponível"""
        try:
            import torch
            return torch.cuda.is_available()
        except:
            return False

    def validate_input(self, input_data: Dict[str, Any]) -> tuple:
        """Valida entrada de acordo com contrato"""
        try:
            # Verificar campos obrigatórios
            if "text" not in input_data:
                return False, "Campo 'text' obrigatório"

            text = input_data.get("text", "").strip()
            if not text:
                return False, "Texto não pode estar vazio"

            if len(text) > 5000:
                return False, "Texto excede limite de 5000 caracteres"

            # Voz (com padrão)
            voice = input_data.get("voice", DEFAULT_VOICE)
            if voice not in SUPPORTED_VOICES:
                return False, "voice_invalid"

            return True, "OK"
        except Exception as e:
            logger.error(f"Erro na validação: {e}")
            return False, "generic_error"

    def synthesize(self, text: str, voice: str) -> tuple:
        """Sintetiza áudio com Kokoro e retorna MP3 base64
        
        Retorna:
            (audio_base64: str, duration_seconds: float)
        
        Levanta exceção se falhar em qualquer etapa.
        """
        try:
            # Validação adicional de voz (segurança)
            if voice not in SUPPORTED_VOICES:
                raise ValueError("voice_invalid")

            if self.pipeline is None:
                raise RuntimeError("Modelo Kokoro não inicializado")

            logger.info(f"Sintetizando com voz '{voice}': {text[:50]}...")

            # Gerar áudio usando KPipeline
            audio_chunks = []
            for _, _, audio_chunk in self.pipeline(text, voice=voice, speed=1.0):
                if audio_chunk is not None:
                    audio_chunks.append(audio_chunk)
            
            if not audio_chunks:
                raise RuntimeError("KPipeline não gerou nenhum chunk de áudio")
            
            # Concatenar chunks com numpy
            audio = np.concatenate(audio_chunks)
            
            if audio is None or len(audio) == 0:
                raise RuntimeError("Síntese retornou áudio vazio")

            # Converter para numpy se necessário
            if not isinstance(audio, np.ndarray):
                audio = np.array(audio, dtype=np.float32)

            # Calcular duração em segundos
            duration_seconds = len(audio) / SAMPLE_RATE

            # Salvar como WAV temporário
            logger.info("Convertendo para MP3...")
            sf.write(TEMP_WAV, audio, SAMPLE_RATE)

            # Converter WAV para MP3 com ffmpeg (OBRIGATÓRIO)
            result = subprocess.run(
                [
                    'ffmpeg',
                    '-i', TEMP_WAV,
                    '-acodec', 'libmp3lame',
                    '-ab', '128k',
                    '-y',
                    TEMP_MP3
                ],
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                logger.error(f"ffmpeg falhou: {result.stderr}")
                raise RuntimeError("Falha ao converter para MP3")

            # Ler MP3 e validar header
            with open(TEMP_MP3, 'rb') as f:
                mp3_bytes = f.read()

            if not validate_mp3_header(mp3_bytes):
                logger.error(f"Header MP3 inválido. Magic bytes: {mp3_bytes[:4].hex()}")
                raise RuntimeError("Arquivo MP3 gerado tem header inválido")

            # Converter para base64
            audio_base64 = base64.b64encode(mp3_bytes).decode('utf-8')

            logger.info(f"✓ Síntese completa. Duração: {duration_seconds:.2f}s")
            return audio_base64, duration_seconds

        except Exception as e:
            logger.error(f"Erro na síntese: {e}")
            logger.error(traceback.format_exc())
            raise
        finally:
            # Cleanup
            for temp_file in [TEMP_WAV, TEMP_MP3]:
                if os.path.exists(temp_file):
                    try:
                        os.remove(temp_file)
                    except:
                        pass

    def handle(self, job: Dict[str, Any]) -> Dict[str, Any]:
        """Handler principal do RunPod"""
        try:
            input_data = job.get("input", {})

            # Validar entrada
            is_valid, validation_msg = self.validate_input(input_data)
            if not is_valid:
                if validation_msg == "voice_invalid":
                    return {
                        "output": {
                            "error": {
                                "codigo": "ERR_VOZ_INVALIDA",
                                "mensagem": "Voz inválida. Use pf_dora, pm_alex ou pm_santa."
                            }
                        }
                    }
                else:
                    return {
                        "output": {
                            "error": {
                                "codigo": "ERR_PROCESSAMENTO",
                                "mensagem": "Não foi possível gerar a voz agora. Tente novamente em instantes."
                            }
                        }
                    }

            # Extrair parâmetros
            text = input_data.get("text", "").strip()
            voice = input_data.get("voice", DEFAULT_VOICE)

            # Sintetizar
            try:
                audio_base64, duration = self.synthesize(text, voice)
            except ValueError as ve:
                # Erro de voz inválida
                logger.error(f"Erro de validação de voz: {ve}")
                return {
                    "output": {
                        "error": {
                            "codigo": "ERR_VOZ_INVALIDA",
                            "mensagem": "Voz inválida. Use pf_dora, pm_alex ou pm_santa."
                        }
                    }
                }

            # Resposta bem-sucedida
            return {
                "output": {
                    "audio": audio_base64,
                    "duracao_segundos": round(duration, 2)
                }
            }

        except Exception as e:
            logger.error(f"Erro no handler: {e}")
            logger.error(traceback.format_exc())
            return {
                "output": {
                    "error": {
                        "codigo": "ERR_PROCESSAMENTO",
                        "mensagem": "Não foi possível gerar a voz agora. Tente novamente em instantes."
                    }
                }
            }


# Inicializar handler global
handler_instance = KokoroHandler()


def handler(job: Dict[str, Any]) -> Dict[str, Any]:
    """Entrypoint do RunPod"""
    return handler_instance.handle(job)


# Iniciar RunPod Serverless
if __name__ == "__main__":
    try:
        import runpod
        logger.info("Iniciando RunPod Serverless...")
        runpod.serverless.start({"handler": handler})
    except ImportError:
        logger.error("runpod não disponível")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Erro ao iniciar: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)
