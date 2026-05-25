# 🔐 Crypto Pipeline

Pipeline de criptografia paralela com Docker, Redis e interface web. Divide um arquivo em partes, criptografa cada parte em paralelo com AES-256-GCM usando workers independentes, e remonta o arquivo original com integridade garantida.

---

## Arquitetura

```
[Upload via browser]
        ↓
   [API FastAPI]  →  divide o arquivo em chunks
        ↓
  [Redis Queue]   →  enfileira cada parte como tarefa
        ↓
[Worker 1..N]     →  cada worker pega uma tarefa e criptografa (AES-256-GCM)
        ↓
 [Volume Docker]  →  partes criptografadas armazenadas
        ↓
    [Joiner]      →  aguarda todas as partes, descriptografa e remonta
        ↓
[Download via browser]
```

---

## Tecnologias

| Componente | Tecnologia |
|---|---|
| Interface web | HTML + Nginx |
| API | Python / FastAPI |
| Fila de tarefas | Redis 7 |
| Criptografia | AES-256-GCM (cryptography) |
| Orquestração | Docker Compose |

---

## Estrutura do projeto

```
Crypto-Pipeline/
├── docker-compose.yml
├── .env                        # chaves geradas localmente (não commitar)
├── api/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── main.py                 # upload, status, download
├── worker/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── worker.py               # consome fila e criptografa
├── joiner/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── joiner.py               # remonta e descriptografa
├── frontend/
│   ├── Dockerfile
│   └── index.html              # interface de upload e progresso
├── input/                      # coloque o arquivo aqui (ignorado pelo git)
└── output/                     # arquivo reconstruído aparece aqui (ignorado pelo git)
```

---

## Como rodar

### 1. Pré-requisitos

- Docker >= 24
- Docker Compose >= 2.20
- Python 3 (apenas para gerar as chaves)

### 2. Clone o repositório

```bash
git clone git@github.com:ernane2022/Crypto-Pipeline.git
cd Crypto-Pipeline
```

### 3. Gere as chaves de criptografia

```bash
cat > .env << EOF
AES_KEY_B64=$(python3 -c "import os,base64; print(base64.b64encode(os.urandom(32)).decode())")
BASE_IV_HEX=$(python3 -c "import os; print(os.urandom(8).hex())")
EOF
```

> ⚠️ O arquivo `.env` contém a chave AES. Nunca o versione no git.

### 4. Suba o pipeline

```bash
docker compose up --build
```

### 5. Acesse a interface

Abra [http://localhost:3000](http://localhost:3000) no navegador, faça o upload do arquivo e acompanhe o progresso em tempo real.

### 6. Escalonamento dinâmico

Para aumentar o número de workers sem parar o sistema:

```bash
docker compose up --scale worker=8
```

---

## Como funciona a criptografia

Cada parte é criptografada com **AES-256-GCM** usando um IV indexado:

```
IV (12 bytes) = BASE_IV (8 bytes) + índice da parte (4 bytes)
```

Isso garante que:
- Cada parte tem um IV único → segurança criptográfica
- Reordenar partes invalida a descriptografia → integridade
- O AAD (Additional Authenticated Data) autentica metadados como `job_id`, `part_index` e `num_parts` → adulteração detectada

---

## Verificando integridade

Após o download, compare o hash do arquivo original com o reconstruído:

```bash
md5sum input/arquivo.pdf
md5sum output/arquivo.pdf
# Os hashes devem ser idênticos
```

---

## Variáveis de ambiente

| Variável | Descrição | Padrão |
|---|---|---|
| `AES_KEY_B64` | Chave AES-256 em base64 (32 bytes) | obrigatório |
| `BASE_IV_HEX` | IV base em hex (8 bytes) | obrigatório |
| `CHUNK_SIZE` | Tamanho de cada parte em bytes | `5242880` (5MB) |
| `REDIS_URL` | URL de conexão com o Redis | `redis://redis:6379` |

---

## Serviços e portas

| Serviço | Porta | Descrição |
|---|---|---|
| Frontend | `3000` | Interface web (Nginx) |
| API | `8000` | FastAPI (upload/status/download) |
| Redis | `6379` | Fila de tarefas |

---

## Licença

MIT