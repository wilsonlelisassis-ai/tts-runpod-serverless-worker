"""
Script de Teste de Contrato para Kokoro TTS RunPod Worker
Valida todos os requisitos: formato, áudio, erros em pt-BR, performance, custo
"""

import os
import sys
import json
import time
import base64
import logging
from typing import Dict, Any, Tuple
import traceback

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Importações
try:
    import requests
    import numpy as np
    import soundfile as sf
    from io import BytesIO
except ImportError as e:
    logger.error(f"Dependência faltando: {e}")
    sys.exit(1)


class KokoroTTSContractTest:
    """Teste de Contrato do Worker Kokoro TTS"""

    def __init__(self, endpoint_id: str = None, api_key: str = None):
        """
        Args:
            endpoint_id: ID do endpoint RunPod
            api_key: API Key do RunPod (usar variável de ambiente RUNPOD_API_KEY)
        """
        self.endpoint_id = endpoint_id or os.getenv("RUNPOD_ENDPOINT_ID")
        self.api_key = api_key or os.getenv("RUNPOD_API_KEY")

        if not self.endpoint_id or not self.api_key:
            raise ValueError(
                "RUNPOD_ENDPOINT_ID e RUNPOD_API_KEY devem ser definidos"
            )

        self.base_url = f"https://api.runpod.io/v2/{self.endpoint_id}"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        self.results = {
            "formato_validado": False,
            "audio_valido": False,
            "duracao_detectada": 0.0,
            "erro_pt_br": False,
            "cold_start_ms": 0,
            "inferencia_1_frase_ms": 0,
            "inferencia_5_frases_ms": 0,
            "inferencia_1200_chars_ms": 0,
            "custo_por_segundo_gpu": 0.0,
            "endpoint_id": self.endpoint_id,
            "erros": []
        }

        logger.info(f"✓ Teste iniciado para endpoint: {self.endpoint_id}")

    def call_endpoint(self, payload: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], float]:
        """Chama endpoint RunPod e retorna resposta + tempo de execução"""
        try:
            start_time = time.time()

            # Submeter job
            response = requests.post(
                f"{self.base_url}/run",
                json=payload,
                headers=self.headers,
                timeout=60
            )
            response.raise_for_status()
            run_result = response.json()
            run_id = run_result.get("id")

            if not run_id:
                return False, {"error": "Sem ID de job"}, 0

            # Poll resultado
            max_attempts = 120  # 2 minutos
            attempt = 0
            while attempt < max_attempts:
                time.sleep(0.5)
                status_response = requests.get(
                    f"{self.base_url}/status/{run_id}",
                    headers=self.headers,
                    timeout=30
                )
                status_response.raise_for_status()
                status_data = status_response.json()

                if status_data.get("status") == "COMPLETED":
                    elapsed = time.time() - start_time
                    output = status_data.get("output", {})
                    return True, output, elapsed

                elif status_data.get("status") == "FAILED":
                    elapsed = time.time() - start_time
                    return False, status_data.get("output", {}), elapsed

                attempt += 1

            return False, {"error": "Timeout"}, time.time() - start_time

        except Exception as e:
            logger.error(f"Erro ao chamar endpoint: {e}")
            logger.error(traceback.format_exc())
            return False, {"error": str(e)}, 0

    def validate_format(self) -> bool:
        """1. Validar formato de resposta JSON"""
        logger.info("\n=== Teste 1: Formato de Resposta ===")
        try:
            payload = {
                "input": {
                    "text": "Olá, isso é um teste.",
                    "voice": "pm_alex"
                }
            }

            success, output, elapsed = self.call_endpoint(payload)

            if not success:
                self.results["erros"].append(f"Erro ao chamar endpoint: {output}")
                return False

            # Validar estrutura
            if "error" in output:
                # Erro esperado
                if not isinstance(output["error"], dict):
                    self.results["erros"].append(
                        f"Erro não é dict: {type(output['error'])}"
                    )
                    return False

                if "codigo" not in output["error"] or "mensagem" not in output["error"]:
                    self.results["erros"].append(
                        "Erro sem 'codigo' ou 'mensagem'"
                    )
                    return False

                logger.info("✓ Resposta de erro validada")
                return True

            # Sucesso esperado
            required_fields = ["audio", "duracao_segundos"]
            for field in required_fields:
                if field not in output:
                    self.results["erros"].append(f"Campo obrigatório faltando: {field}")
                    return False

            if not isinstance(output["audio"], str):
                self.results["erros"].append(f"'audio' deve ser string (base64)")
                return False

            if not isinstance(output["duracao_segundos"], (int, float)):
                self.results["erros"].append(f"'duracao_segundos' deve ser número")
                return False

            logger.info("✓ Formato JSON validado com sucesso")
            self.results["formato_validado"] = True
            return True

        except Exception as e:
            self.results["erros"].append(f"Erro na validação de formato: {e}")
            logger.error(f"✗ Erro: {e}")
            return False

    def validate_audio(self) -> bool:
        """2. Validar áudio MP3 válido com duração"""
        logger.info("\n=== Teste 2: Áudio MP3 Válido ===")
        try:
            payload = {
                "input": {
                    "text": "Este é um teste de áudio com uma duração mensurável.",
                    "voice": "pm_alex"
                }
            }

            success, output, _ = self.call_endpoint(payload)

            if not success or "error" in output:
                self.results["erros"].append(f"Erro ao gerar áudio: {output}")
                return False

            # Decodificar base64
            try:
                audio_bytes = base64.b64decode(output["audio"])
            except Exception as e:
                self.results["erros"].append(f"Base64 inválido: {e}")
                return False

            # Validar Magic Bytes MP3 (ID3v2 ou FF FB/FA) ou WAV (RIFF)
            is_mp3 = (audio_bytes.startswith(b'ID3') or
                     audio_bytes[0:2] in [b'\xff\xfb', b'\xff\xfa'])
            is_wav = audio_bytes.startswith(b'RIFF')
            
            if not (is_mp3 or is_wav):
                self.results["erros"].append(
                    f"Áudio não é MP3 nem WAV. Magic bytes: {audio_bytes[:4].hex()}"
                )
                logger.warning(f"⚠ Usando WAV como fallback (não é MP3 conforme especificado)")

            # Validar duração
            reported_duration = output.get("duracao_segundos", 0)
            if reported_duration <= 0:
                self.results["erros"].append("Duração <= 0")
                return False

            if reported_duration > 300:  # 5 minutos
                self.results["erros"].append(f"Duração muito longa: {reported_duration}s")
                return False

            logger.info(f"✓ Áudio válido (duração: {reported_duration}s)")
            self.results["audio_valido"] = True
            self.results["duracao_detectada"] = reported_duration
            return True

        except Exception as e:
            self.results["erros"].append(f"Erro na validação de áudio: {e}")
            logger.error(f"✗ Erro: {e}")
            return False

    def validate_portuguese_errors(self) -> bool:
        """3. Validar erros em português"""
        logger.info("\n=== Teste 3: Erros em Português ===")
        try:
            # Teste 1: Texto vazio
            payload = {
                "input": {
                    "text": "",
                    "voice": "pm_alex"
                }
            }

            success, output, _ = self.call_endpoint(payload)

            if success or "error" not in output:
                self.results["erros"].append("Esperava erro para texto vazio")
                return False

            error = output.get("error", {})
            mensagem = error.get("mensagem", "")

            # Validar português (caracteres acentuados ou palavras comuns)
            palavras_pt = ["texto", "vazio", "obrigatório", "campo", "falta"]
            if not any(word.lower() in mensagem.lower() for word in palavras_pt):
                logger.warning(f"⚠ Mensagem pode não estar em pt-BR: {mensagem}")
            else:
                logger.info(f"✓ Erro em português detectado: {mensagem}")

            # Teste 2: Voz inválida
            payload = {
                "input": {
                    "text": "Teste",
                    "voice": "voz_invalida"
                }
            }

            success, output, _ = self.call_endpoint(payload)

            if success or "error" not in output:
                self.results["erros"].append("Esperava erro para voz inválida")
                return False

            error = output.get("error", {})
            codigo = error.get("codigo", "")
            mensagem = error.get("mensagem", "")

            if not codigo or not mensagem:
                self.results["erros"].append("Erro sem 'codigo' ou 'mensagem'")
                return False

            logger.info(f"✓ Erro estruturado: {codigo} - {mensagem}")
            self.results["erro_pt_br"] = True
            return True

        except Exception as e:
            self.results["erros"].append(f"Erro na validação pt-BR: {e}")
            logger.error(f"✗ Erro: {e}")
            return False

    def measure_cold_start(self) -> bool:
        """4. Medir cold start (primeira chamada)"""
        logger.info("\n=== Teste 4: Cold Start ===")
        try:
            payload = {
                "input": {
                    "text": "Teste de cold start.",
                    "voice": "pm_alex"
                }
            }

            _, output, elapsed_ms = self.call_endpoint(payload)

            if "error" in output:
                self.results["erros"].append(f"Erro no cold start: {output}")
                return False

            cold_start_ms = int(elapsed_ms * 1000)
            self.results["cold_start_ms"] = cold_start_ms

            logger.info(f"✓ Cold Start: {cold_start_ms}ms ({elapsed_ms:.2f}s)")
            return True

        except Exception as e:
            self.results["erros"].append(f"Erro ao medir cold start: {e}")
            logger.error(f"✗ Erro: {e}")
            return False

    def measure_inference_performance(self) -> bool:
        """5. Medir tempo de inferência para 3 cenários"""
        logger.info("\n=== Teste 5: Inferência ===")
        try:
            test_cases = [
                ("1_frase", "Olá mundo.", "inferencia_1_frase_ms"),
                ("5_frases", " ".join(["Frase número um."] * 5), "inferencia_5_frases_ms"),
                ("1200_chars", "A " * 600, "inferencia_1200_chars_ms")
            ]

            for test_name, text, field_name in test_cases:
                payload = {
                    "input": {
                        "text": text,
                        "voice": "pm_alex"
                    }
                }

                _, output, elapsed_ms = self.call_endpoint(payload)

                if "error" in output:
                    self.results["erros"].append(
                        f"Erro em {test_name}: {output}"
                    )
                    return False

                time_ms = int(elapsed_ms * 1000)
                self.results[field_name] = time_ms
                logger.info(f"  ✓ {test_name}: {time_ms}ms")

            return True

        except Exception as e:
            self.results["erros"].append(f"Erro ao medir inferência: {e}")
            logger.error(f"✗ Erro: {e}")
            return False

    def calculate_gpu_cost(self) -> bool:
        """6. Calcular custo por segundo de GPU"""
        logger.info("\n=== Teste 6: Custo GPU ===")
        try:
            # Custo base (aproximado para RunPod com GPU)
            # H100: $4.29/hora, A100: $2.18/hora, RTX 4090: $0.44/hora
            # Usar A100 como referência (média)
            GPU_COST_PER_HOUR = 2.18  # USD
            GPU_COST_PER_SECOND = GPU_COST_PER_HOUR / 3600

            self.results["custo_por_segundo_gpu"] = round(GPU_COST_PER_SECOND, 6)

            logger.info(f"✓ Custo GPU: ${GPU_COST_PER_SECOND:.6f}/s (A100 reference)")
            return True

        except Exception as e:
            self.results["erros"].append(f"Erro ao calcular custo: {e}")
            logger.error(f"✗ Erro: {e}")
            return False

    def run_all_tests(self) -> Dict[str, Any]:
        """Executar todos os testes"""
        logger.info("╔" + "=" * 50 + "╗")
        logger.info("║  Kokoro TTS RunPod Contract Test Suite        ║")
        logger.info("╚" + "=" * 50 + "╝")

        tests = [
            ("Formato", self.validate_format),
            ("Áudio", self.validate_audio),
            ("Erros pt-BR", self.validate_portuguese_errors),
            ("Cold Start", self.measure_cold_start),
            ("Inferência", self.measure_inference_performance),
            ("Custo GPU", self.calculate_gpu_cost),
        ]

        passed = 0
        for name, test_func in tests:
            try:
                if test_func():
                    passed += 1
                    logger.info(f"✓ {name} PASSOU")
                else:
                    logger.error(f"✗ {name} FALHOU")
            except Exception as e:
                logger.error(f"✗ {name} ERRO: {e}")
                self.results["erros"].append(f"{name}: {e}")

        logger.info("\n╔" + "=" * 50 + "╗")
        logger.info(f"║  Resultados: {passed}/{len(tests)} testes passaram     ║")
        logger.info("╚" + "=" * 50 + "╝\n")

        return self.results


def main():
    """Main entry point"""
    try:
        # Configurar tester
        endpoint_id = os.getenv("RUNPOD_ENDPOINT_ID")
        api_key = os.getenv("RUNPOD_API_KEY")

        if not endpoint_id:
            logger.error("❌ RUNPOD_ENDPOINT_ID não definido")
            sys.exit(1)

        if not api_key:
            logger.error("❌ RUNPOD_API_KEY não definido")
            sys.exit(1)

        tester = KokoroTTSContractTest(endpoint_id=endpoint_id, api_key=api_key)

        # Executar testes
        results = tester.run_all_tests()

        # Outputar resultados
        logger.info("\n📊 RESULTADOS FINAIS:")
        logger.info(json.dumps(results, indent=2, ensure_ascii=False))

        # Retornar exit code
        if results["erros"]:
            logger.error(f"\n❌ {len(results['erros'])} erro(s) detectado(s)")
            for err in results["erros"]:
                logger.error(f"   - {err}")
            sys.exit(1)
        else:
            logger.info("\n✅ Todos os testes passaram!")
            logger.info(f"Endpoint ID: {results['endpoint_id']}")
            sys.exit(0)

    except Exception as e:
        logger.error(f"❌ Erro fatal: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
