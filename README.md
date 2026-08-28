# Kokoro TTS RunPod Serverless Worker

Implementação serverless de Text-To-Speech usando Kokoro TTS em RunPod.

## Características

- ✅ Suporte a 3 vozes português: `pf_dora`, `pm_alex`, `pm_santa`
- ✅ Saída em MP3 (base64) com duração em segundos
- ✅ Erros estruturados em português
- ✅ Warm-up de modelos durante build
- ✅ Sem cold start para workers
- ✅ Compatível com Queue Mode no RunPod

## Arquivos Obrigatórios

```
.
├── Dockerfile              # Build image fixa (PyTorch 2.5.1-CUDA12.4)
├── handler.py             # Handler serverless RunPod
├── download_models.py     # Download e warm-up no build
├── requirements.txt       # Dependências Python
├── test_runpod_tts_contract.py  # Suite de testes
├── README.md              # Este arquivo
└── .gitignore             # Git ignore
```

## Build

```bash
# Build com tag v1 (NUNCA :latest)
docker build -t kokoro-tts-runpod:v1 .

# Tag para seu registry
docker tag kokoro-tts-runpod:v1 <seu-registry>/kokoro-tts-runpod:v1

# Push
docker push <seu-registry>/kokoro-tts-runpod:v1
```

## Deploy no RunPod

1. Vá para [RunPod Console](https://www.runpod.io/console/my-endpoints)
2. **New Endpoint** → Serverless
3. **Container Image**: `<seu-registry>/kokoro-tts-runpod:v1`
4. **Handler Path**: `handler.py`
5. **Dockerfile path**: `Dockerfile`
6. **Build context**: `.`
7. **Configuration**:
   - **Mode**: Queue (não Load Balancer)
   - **Workers Min**: 0
   - **Workers Max**: 1
   - **Idle Timeout**: 5 segundos

## Contrato API

### Requisição

```json
{
  "input": {
    "text": "Olá, como você está?",
    "voice": "pm_alex"
  }
}
```

**Vozes disponíveis**: `pf_dora`, `pm_alex`, `pm_santa`

### Resposta (Sucesso)

```json
{
  "audio": "<base64 MP3>",
  "duracao_segundos": 2.5
}
```

### Resposta (Erro)

```json
{
  "error": {
    "codigo": "ERR_VALIDACAO",
    "mensagem": "Texto não pode estar vazio"
  }
}
```

## Testando Localmente

### Pré-requisitos

```bash
pip install -r requirements.txt
```

### Com Worker RunPod

```bash
export RUNPOD_ENDPOINT_ID="seu-endpoint-id"
export RUNPOD_API_KEY="sua-api-key"
export RUNPOD_GPU_PRICE_PER_HOUR_USD="2.18"

python3 test_runpod_tts_contract.py
```

## Variáveis de Ambiente

- `KOKORO_MODEL_DIR`: Diretório para cache de modelos (padrão: `/app/models/kokoro`)
- `RUNPOD_API_KEY`: API Key do RunPod
- `RUNPOD_ENDPOINT_ID`: ID do endpoint
- `RUNPOD_GPU_PRICE_PER_HOUR_USD`: Custo GPU/hora para cálculo de custo

## Especificações Técnicas

- **Imagem base**: `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime`
- **Modelo**: Kokoro-82M (hexgrad)
- **Sample Rate**: 24000 Hz
- **Formato saída**: MP3 (128 kbps)
- **Max caracteres**: 5000
- **Linguagem**: Português (código "p")

## Estrutura do Handler

```python
# Entrada esperada
{
  "input": {
    "text": "string",      # Obrigatório
    "voice": "pm_alex"     # Opcional (padrão)
  }
}

# Saída sucesso
{
  "audio": "base64_mp3",
  "duracao_segundos": 2.5
}

# Saída erro
{
  "error": {
    "codigo": "ERR_XXX",
    "mensagem": "mensagem em português"
  }
}
```

## Troubleshooting

### Erro: "KPipeline não encontrado"
Verifique se `kokoro>=0.9.4` está instalado em `requirements.txt`

### Erro: "ffmpeg falhou"
O sistema deve ter `ffmpeg` e `libmp3lame` instalados (feito no Dockerfile)

### Cold start longo
Verificar logs do build: o download_models.py deve rodar durante build, não no primeiro job

### Áudio vazio ou truncado
Validar que o texto não tem caracteres especiais problemáticos; testar com string simples

## Licença

MIT
