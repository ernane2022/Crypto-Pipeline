import os, math, json, uuid, asyncio
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import redis.asyncio as aioredis

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

REDIS_URL  = os.getenv("REDIS_URL", "redis://redis:6379")
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 5 * 1024 * 1024))
PARTS_DIR  = "/data/parts"
ENC_DIR    = "/data/encrypted"
OUTPUT_DIR = "/output"

os.makedirs(PARTS_DIR, exist_ok=True)
os.makedirs(ENC_DIR,   exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

async def get_redis():
    return await aioredis.from_url(REDIS_URL, decode_responses=True)

# ─── Upload e enfileiramento ─────────────────────────────────────────────────
@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    job_id   = str(uuid.uuid4())[:8]
    data     = await file.read()
    n_parts  = math.ceil(len(data) / CHUNK_SIZE)

    # Salva as partes no volume
    parts_info = []
    for i in range(n_parts):
        start = i * CHUNK_SIZE
        chunk = data[start : start + CHUNK_SIZE]
        path  = f"{PARTS_DIR}/{job_id}_part_{i:04d}.bin"
        with open(path, "wb") as f:
            f.write(chunk)
        parts_info.append({"index": i, "path": path, "size": len(chunk)})

    # Metadados do job
    meta = {
        "job_id":        job_id,
        "filename":      file.filename,
        "original_size": len(data),
        "num_parts":     n_parts,
        "parts":         parts_info,
        "done_parts":    0,
        "status":        "splitting",
    }
    r = await get_redis()
    await r.set(f"job:{job_id}:meta", json.dumps(meta))
    await r.set(f"job:{job_id}:status", "queued")

    # Enfileira cada parte como uma tarefa independente
    for i in range(n_parts):
        task = json.dumps({"job_id": job_id, "part_index": i, "num_parts": n_parts,
                           "original_size": len(data), "filename": file.filename})
        await r.rpush("parts_queue", task)

    # Dispara o joiner em background (fica aguardando todas as partes)
    asyncio.create_task(wait_and_join(job_id, n_parts))

    return {"job_id": job_id, "num_parts": n_parts, "file_size": len(data)}

# ─── Status do job ───────────────────────────────────────────────────────────
@app.get("/status/{job_id}")
async def status(job_id: str):
    r    = await get_redis()
    meta = await r.get(f"job:{job_id}:meta")
    if not meta:
        return {"error": "job não encontrado"}
    return json.loads(meta)

# ─── Download do arquivo reconstruído ────────────────────────────────────────
@app.get("/download/{job_id}")
async def download(job_id: str):
    r    = await get_redis()
    meta = json.loads(await r.get(f"job:{job_id}:meta"))
    path = f"{OUTPUT_DIR}/{job_id}_{meta['filename']}"
    if not os.path.exists(path):
        return {"error": "arquivo ainda não disponível"}
    return FileResponse(path, filename=meta["filename"], media_type="application/octet-stream")

# ─── Aguarda todas as partes e aciona o joiner via Redis ─────────────────────
async def wait_and_join(job_id: str, n_parts: int):
    r = await get_redis()
    while True:
        done = int(await r.get(f"job:{job_id}:done_parts") or 0)
        if done >= n_parts:
            await r.rpush("join_queue", json.dumps({"job_id": job_id}))
            break
        await asyncio.sleep(1)