import os, math, json

input_file  = os.getenv("INPUT_FILE", "/input/arquivo.bin")
num_parts   = int(os.getenv("NUM_PARTS", 4))
chunk_size  = int(os.getenv("CHUNK_SIZE", 64 * 1024 * 1024))  # 64MB default
parts_dir   = "/data/parts"
meta_path   = "/data/meta.json"

os.makedirs(parts_dir, exist_ok=True)

with open(input_file, "rb") as f:
    data = f.read()

total_size = len(data)
# Recalcula num_parts baseado no chunk_size real
num_parts = math.ceil(total_size / chunk_size)

print(f"Arquivo: {total_size} bytes → {num_parts} partes de ~{chunk_size // 1024}KB")

parts_info = []
for i in range(num_parts):
    start  = i * chunk_size
    end    = min(start + chunk_size, total_size)
    chunk  = data[start:end]
    path   = f"{parts_dir}/part_{i:04d}.bin"

    with open(path, "wb") as pf:
        pf.write(chunk)

    parts_info.append({
        "index":  i,
        "path":   path,
        "size":   len(chunk),
        "start":  start,
        "end":    end,
    })
    print(f"  part_{i:04d}.bin → {len(chunk)} bytes")

# Metadados que os workers e o joiner vão ler
meta = {
    "original_size": total_size,
    "num_parts":     num_parts,
    "parts":         parts_info,
}
with open(meta_path, "w") as mf:
    json.dump(meta, mf, indent=2)

print(f"Metadados salvos em {meta_path}")
print("Splitter concluído.")