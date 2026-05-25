import os, json, struct, base64
import redis
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

REDIS_URL  = os.getenv("REDIS_URL", "redis://redis:6379")
OUTPUT_DIR = "/output"
KEY        = base64.b64decode(os.getenv("AES_KEY_B64"))

os.makedirs(OUTPUT_DIR, exist_ok=True)

r      = redis.from_url(REDIS_URL, decode_responses=True)
aesgcm = AESGCM(KEY)

print("Joiner aguardando jobs na fila...")

while True:
    _, raw = r.blpop("join_queue", timeout=0)
    task   = json.loads(raw)
    job_id = task["job_id"]

    meta          = json.loads(r.get(f"job:{job_id}:meta"))
    num_parts     = meta["num_parts"]
    original_size = meta["original_size"]
    filename      = meta["filename"]
    output_path   = f"{OUTPUT_DIR}/{job_id}_{filename}"

    print(f"[{job_id}] Remontando {num_parts} partes → {original_size} bytes...")

    try:
        result = b""
        for i in range(num_parts):
            enc_path = f"/data/encrypted/{job_id}_part_{i:04d}.enc"

            with open(enc_path, "rb") as f:
                aad_len    = struct.unpack(">I", f.read(4))[0]
                aad        = f.read(aad_len)
                iv         = f.read(12)
                ciphertext = f.read()

            aad_data = json.loads(aad.decode())
            assert aad_data["part_index"] == i,      f"Índice AAD incorreto na parte {i}"
            assert aad_data["num_parts"]  == num_parts, f"num_parts AAD incorreto na parte {i}"

            plaintext = aesgcm.decrypt(iv, ciphertext, aad)
            result   += plaintext
            print(f"[{job_id}]   parte {i:04d} → {len(plaintext)} bytes ✓")

        if len(result) != original_size:
            raise ValueError(f"Tamanho final {len(result)} ≠ {original_size}")

        with open(output_path, "wb") as f:
            f.write(result)

        # Atualiza status para "done"
        meta["status"]      = "done"
        meta["output_path"] = output_path
        r.set(f"job:{job_id}:meta", json.dumps(meta))
        print(f"[{job_id}] ✅ {filename} reconstruído com sucesso!")

    except (InvalidTag, AssertionError, ValueError) as e:
        meta["status"] = "error"
        meta["error"]  = str(e)
        r.set(f"job:{job_id}:meta", json.dumps(meta))
        print(f"[{job_id}] ❌ Erro: {e}")