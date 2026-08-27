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
from typing import Dict, Any
import io

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Importações de TTS
try:
    from kokoro import KokoroTTS
    logger.info("✓ Kokoro importado com sucesso")
except ImportError as e:
    logger.error(f"✗ Erro ao importar Kokoro: {e}")
    KokoroTTS = None

try:
    import soundfile as sf
    import numpy as np
    logger.info("✓ soundfile e numpy importados com sucesso")
except ImportError as e:
    logger.error(f"✗ Erro ao importar soundfile/numpy: {e}")


# Constantes
MODEL_DIR = os.getenv("KOKORO_MODEL_DIR", "/app/models/kokoro")
SUPPORTED_VOICES = ["pf_dora", "pm_alex", "pm_santa"]
DEFAULT_VOICE = "pm_alex"
SAMPLE_RATE = 24000  # Kokoro padrão


class KokoroHandler:
    def __init__(self):
        self.model = None
        self.tts = None
        self.initialize_model()

    def initialize_model(self):
        """Inicializa o modelo Kokoro na memória (warm-up)"""
        try:
            if KokoroTTS is None:
                raise ImportError("Kokoro não disponível")

            logger.info(f"Carregando modelo Kokoro de {MODEL_DIR}...")
            self.tts = KokoroTTS(model_dir=MODEL_DIR)
            logger.info("✓ Modelo Kokoro carregado com sucesso")
            return True
        except Exception as e:
            logger.error(f"✗ Erro ao carregar modelo: {e}")
            logger.error(traceback.format_exc())
            return False

    def validate_input(self, input_data: Dict[str, Any]) -> tuple[bool, str]:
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
                return False, f"Voz '{voice}' não suportada. Use: {', '.join(SUPPORTED_VOICES)}"

            return True, "OK"
        except Exception as e:
            logger.error(f"Erro na validação: {e}")
            return False, "Erro ao validar entrada"

    def synthesize(self, text: str, voice: str) -> tuple[str, float]:
        """Sintetiza áudio com Kokoro
        
        Retorna:
            (audio_base64: str, duration_seconds: float)
        """
        try:
            if self.tts is None:
                raise RuntimeError("Modelo Kokoro não inicializado")

            logger.info(f"Sintetizando com voz '{voice}': {text[:50]}...")

            # Gerar áudio (retorna numpy array em 24kHz)
            audio = self.tts.synthesize(text, voice=voice)

            if audio is None or len(audio) == 0:
                raise RuntimeError("Síntese retornou áudio vazio")

            # Converter para numpy se necessário
            if not isinstance(audio, np.ndarray):
                audio = np.array(audio, dtype=np.float32)

            # Calcular duração em segundos
            duration_seconds = len(audio) / SAMPLE_RATE

            # Converter para MP3 base64
            try:
                from pydub import AudioSegment
                import subprocess
                
                # Salvar como WAV temporário em memória
                wav_buffer = io.BytesIO()
                sf.write(wav_buffer, audio, SAMPLE_RATE, format='WAV')
                wav_buffer.seek(0)

                # Converter WAV para MP3 usando pydub
                try:
                    audio_segment = AudioSegment.from_wav(wav_buffer)
                    mp3_buffer = io.BytesIO()
                    audio_segment.export(mp3_buffer, format="mp3", bitrate="128k")
                    mp3_buffer.seek(0)
                    mp3_bytes = mp3_buffer.read()
                except Exception as pydub_err:
                    logger.warning(f"pydub falhou: {pydub_err}, usando WAV como fallback")
                    wav_buffer.seek(0)
                    mp3_bytes = wav_buffer.read()

            except ImportError:
                # Fallback: retornar como WAV base64 se pydub não disponível
                logger.warning("pydub não disponível, usando WAV")
                wav_buffer = io.BytesIO()
                sf.write(wav_buffer, audio, SAMPLE_RATE, format='WAV')
                wav_buffer.seek(0)
                mp3_bytes = wav_buffer.read()

            # Converter para base64
            audio_base64 = base64.b64encode(mp3_bytes).decode('utf-8')

            logger.info(f"✓ Síntese completa. Duração: {duration_seconds:.2f}s, Base64 size: {len(audio_base64)} chars")
            return audio_base64, duration_seconds

        except Exception as e:
            logger.error(f"Erro na síntese: {e}")
            logger.error(traceback.format_exc())
            raise

    def handle(self, job: Dict[str, Any]) -> Dict[str, Any]:
        """Handler principal do RunPod"""
        try:
            input_data = job.get("input", {})

            # Validar entrada
            is_valid, validation_msg = self.validate_input(input_data)
            if not is_valid:
                return {
                    "error": {
                        "codigo": "ERRO_VALIDACAO",
                        "mensagem": validation_msg
                    }
                }

            # Extrair parâmetros
            text = input_data.get("text", "").strip()
            voice = input_data.get("voice", DEFAULT_VOICE)

            # Sintetizar
            audio_base64, duration = self.synthesize(text, voice)

            # Resposta bem-sucedida
            return {
                "audio": audio_base64,
                "duracao_segundos": round(duration, 2),
                "voz": voice,
                "caracteres": len(text)
            }

        except Exception as e:
            logger.error(f"Erro no handler: {e}")
            logger.error(traceback.format_exc())
            return {
                "error": {
                    "codigo": "ERRO_PROCESSAMENTO",
                    "mensagem": f"Erro ao processar requisição: {str(e)}"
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
    except Exception as e:
        logger.error(f"Erro ao iniciar: {e}")
        logger.error(traceback.format_exc())
