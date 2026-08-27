# Kokoro TTS RunPod Serverless Worker

Implementação serverless de **Text-To-Speech com Kokoro** para LELISAI, rodando em RunPod com warm-up de modelos e vozes pt-BR.

## 🎯 Especificações

### Suportes de Vozes
- `pf_dora` - Voz feminina Dora (pt-BR)
- `pm_alex` - Voz masculina Alex (pt-BR)  
- `pm_santa` - Voz masculina Santa (pt-BR)

### Contrato de API

#### Request
```json
{
  "input": {
    "text": "sua frase aqui",
    "voice": "pm_alex"
  }
}
```

#### Response (Sucesso)
```json
{
  "audio": "<base64_mp3>",
  "duracao_segundos": 2.5,
  "voz": "pm_alex",
  "caracteres": 15
}
```

#### Response (Erro)
```json
{
  "error": {
    "codigo": "ERRO_VALIDACAO",
    "mensagem": "Descrição do erro em português"
  }
}
```

### Limitações
- Texto máximo: 5000 caracteres
- Saída: **MP3 em base64** (ou WAV como fallback)
- Duração: em segundos (float)
- Erros: sempre em **português**

---

## 🐳 Docker & Build

### Construir Imagem (Tag Fixa v1)
```bash
docker build -t kokoro-tts-runpod:v1 .
```

**IMPORTANTE:** Sempre use tag fixa `:v1` - NUNCA `:latest`

### Build Features
- ✅ Modelos Kokoro baixados no build
- ✅ Vozes pt-BR pré-aquecidas no build
- ✅ NVIDIA CUDA 12.4.1
- ✅ Sem download no primeiro job

---

## 🚀 RunPod Endpoint

### Requisitos de Configuração
```
workersMin: 0
idleTimeout: 5 (segundos)
workersMax: 1-3 (ajustável conforme custo)
GPU: A100 ou H100 (recomendado)
```

### Criar Endpoint
```bash
# Via RunPod CLI ou Dashboard
# - Selecione a imagem: kokoro-tts-runpod:v1
# - Configure workers: min=0, idle=5s, max=3
# - Salve o ENDPOINT_ID
```

---

## 🧪 Teste de Contrato

Script Python para validar todos os requisitos:

```bash
export RUNPOD_ENDPOINT_ID="seu_endpoint_id_aqui"
export RUNPOD_API_KEY="sua_api_key_aqui"

python3 test_runpod_tts_contract.py
```

### O que é validado
1. ✅ **Formato** - Resposta JSON com campos obrigatórios
2. ✅ **Áudio** - MP3/WAV válido com duração mensurável
3. ✅ **Erros pt-BR** - Mensagens de erro em português
4. ✅ **Cold Start** - Tempo de primeira chamada (ms)
5. ✅ **Inferência** - Performance para 1 frase, 5 frases, 1200 caracteres
6. ✅ **Custo GPU** - Estimativa de custo por segundo

### Saída Esperada
```json
{
  "formato_validado": true,
  "audio_valido": true,
  "duracao_detectada": 2.45,
  "erro_pt_br": true,
  "cold_start_ms": 3200,
  "inferencia_1_frase_ms": 1200,
  "inferencia_5_frases_ms": 2800,
  "inferencia_1200_chars_ms": 4500,
  "custo_por_segundo_gpu": 0.000605,
  "endpoint_id": "seu_endpoint_id",
  "erros": []
}
```

---

## 🔐 Variáveis de Ambiente

### Obrigatórias
```bash
KOKORO_MODEL_DIR=/app/models/kokoro
RUNPOD_API_KEY="sk_xxxx..."  # ⚠️ NÃO commit em código
RUNPOD_ENDPOINT_ID="xxx"      # ⚠️ NÃO commit em código
```

### Opcionais
```bash
RUNPOD_DEBUG_LEVEL=INFO
PYTHONUNBUFFERED=1
```

---

## 📦 Dependências Python

```
runpod==0.10.4
torch==2.2.0
torchaudio==2.2.0
numpy==1.24.3
soundfile==0.12.1
scipy==1.10.1
librosa==0.10.0
pydub==0.25.1
kokoro-tts>=0.1.0
requests>=2.31.0
```

---

## 📁 Estrutura de Arquivos

```
.
├── handler.py                        # Handler principal RunPod
├── test_runpod_tts_contract.py       # Script de teste de contrato
├── Dockerfile                        # Build com warm-up v1
├── README.md                         # Esta documentação
├── LICENSE                           # Apache 2.0
└── .gitignore
```

---

## 🔐 Segurança

### ❌ NUNCA faça commit de:
- `RUNPOD_API_KEY`
- `RUNPOD_ENDPOINT_ID`
- Tokens ou credenciais
- Arquivos `.env`

### ✅ Use variáveis de ambiente:
```bash
# Local (nunca commit)
export RUNPOD_API_KEY="sk_xxxx"
export RUNPOD_ENDPOINT_ID="endpoint_id"

# CI/CD: adicione ao GitHub Secrets
# Settings > Secrets and variables > Actions
```

---

## 🎓 Fluxo de Uso

### 1. Build & Push
```bash
docker build -t kokoro-tts-runpod:v1 .
docker tag kokoro-tts-runpod:v1 myregistry/kokoro-tts-runpod:v1
docker push myregistry/kokoro-tts-runpod:v1
```

### 2. Criar Endpoint RunPod
- Dashboard → Endpoints → Create
- Selecionar imagem `kokoro-tts-runpod:v1`
- Config: workers 0-3, idle 5s
- Deploy
- Copiar `ENDPOINT_ID`

### 3. Testar Contrato
```bash
export RUNPOD_API_KEY="sk_xxxx"
export RUNPOD_ENDPOINT_ID="endpoint_xxx"
python3 test_runpod_tts_contract.py
```

### 4. Usar em Produção
```python
import requests
import json

endpoint_id = "seu_endpoint_id"
api_key = "sua_api_key"

url = f"https://api.runpod.io/v2/{endpoint_id}/run"
headers = {"Authorization": f"Bearer {api_key}"}
payload = {
    "input": {
        "text": "Olá, mundo!",
        "voice": "pm_alex"
    }
}

response = requests.post(url, json=payload, headers=headers)
print(response.json())
```

---

## 📊 Performance Esperada

| Métrica | Valor |
|---------|-------|
| Cold Start | ~3-5s |
| Inferência (1 frase) | ~1-2s |
| Inferência (5 frases) | ~2-3s |
| Inferência (1200 chars) | ~4-6s |
| Custo GPU/s (A100) | ~$0.0006 |

---

## 🐛 Troubleshooting

### Modelo Kokoro não carrega
```
Erro: ImportError: No module named 'kokoro'
Solução: pip install kokoro-tts
```

### Vozes pt-BR não encontradas
```
Erro: Voice 'pm_alex' not found
Solução: Verificar se Dockerfile executou aquecimento correto
```

### Áudio em WAV ao invés de MP3
```
Erro: pydub não disponível
Solução: Instalar ffmpeg: apt-get install ffmpeg
         Instalar pydub: pip install pydub
```

### Timeout no test_contract
```
Erro: Job status: FAILED or TIMEOUT
Solução: Aumentar max_attempts em test_runpod_tts_contract.py
         Verificar logs do worker: RunPod Dashboard
```

---

## 📜 Licença

Apache License 2.0 - Veja [LICENSE](LICENSE)

---

## 👤 Contato & Suporte

**Projeto:** LELISAI TTS Worker  
**Repositório:** [wilsonlelisassis-ai/tts-runpod-serverless-worker](https://github.com/wilsonlelisassis-ai/tts-runpod-serverless-worker)  
**Branch:** `cursor/kokoro-tts-runpod-v1-4efe`

---

**Última atualização:** 2026-08-27  
**Status:** 🟢 Pronto para build e deploy
