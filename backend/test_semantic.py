import sys

from app.services.chunker import chunk_repository
from app.services.repo_scanner import scan_repository
from app.services.vector_store import index_chunks, search_semantic

REPO_ID = "pallets__flask"

mode = sys.argv[1]

if mode == "index":
    path = sys.argv[2]
    scan = scan_repository(path)
    chunks = chunk_repository(REPO_ID, path, scan["files"])
    print(f"Embedding {len(chunks)} chunks (the first run downloads the model, please wait)...")
    index_chunks(REPO_ID, chunks)
    print("Done.")

elif mode == "search":
    for r in search_semantic(REPO_ID, sys.argv[2], top_k=5):
        where = f"{r['file_path']}  lines {r['start_line']}-{r['end_line']}"
        print(f"{where:<55} [{r['symbol_type']}] {r['symbol']}  (distance {r['distance']:.3f})")