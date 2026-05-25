import os, json, struct, base64
import redis
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
ENC_DIR   = "/data/encrypted"
KEY       = base64.b64decode(os.getenv("AES_KEY_B64"))
BASE_IV   = bytes.fromhex(os.getenv("BASE_IV_HEX", "deadbeefcafebabe"))[:8].ljust(8, b'\x00')

os.makedirs(ENC_DIR, exist_ok=True)

r      = redis.from_url(REDIS_URL, decode_responses=True)
aesgcm = AESGCM(KEY)

print("Worker aguardando tarefas na fila...")

while True:
    # blpop bloqueia até chegar uma tarefa (timeout=0 = espera infinita)
    _, raw = r.blpop("parts_queue", timeout=0)
    task   = json.loads(raw)

    job_id       = task["job_id"]
    part_index   = task["part_index"]
    num_parts    = task["num_parts"]
    original_size = task["original_size"]

    input_path  = f"/data/parts/{job_id}_part_{part_index:04d}.bin"
    output_path = f"{ENC_DIR}/{job_id}_part_{part_index:04d}.enc"

    print(f"[{job_id}] Criptografando parte {part_index+1}/{num_parts}...")

    # IV indexado: BASE_IV (8 bytes) + índice (4 bytes)
    iv  = BASE_IV + struct.pack(">I", part_index)
    aad = json.dumps({
        "job_id":        job_id,
        "part_index":    part_index,
        "num_parts":     num_parts,
        "original_size": original_size,
    }).encode()

    with open(input_path, "rb") as f:
        plaintext = f.read()

    ciphertext = aesgcm.encrypt(iv, plaintext, aad)

    with open(output_path, "wb") as f:
        f.write(struct.pack(">I", len(aad)))
        f.write(aad)
        f.write(iv)
        f.write(ciphertext)

    # Incrementa contador de partes prontas do job
    done = r.incr(f"job:{job_id}:done_parts")

    # Atualiza metadados
    meta = json.loads(r.get(f"job:{job_id}:meta"))
    meta["done_parts"] = done
    meta["status"]     = "encrypting" if done < num_parts else "joining"
    r.set(f"job:{job_id}:meta", json.dumps(meta))

    print(f"[{job_id}] Parte {part_index} pronta ({done}/{num_parts})")