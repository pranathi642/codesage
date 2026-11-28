import json
import sys
from collections import Counter

from app.services.chunker import chunk_repository
from app.services.repo_scanner import scan_repository

path = sys.argv[1]
scan = scan_repository(path)
chunks = chunk_repository("flask", path, scan["files"])

print(f"Total chunks: {len(chunks)}")
print("By type:", dict(Counter(c["symbol_type"] for c in chunks)))

longest = max(chunks, key=lambda c: len(c["content"]))
print(f"Longest chunk: {len(longest['content'])} characters ({longest['file_path']})")

sample = next(c for c in chunks if c["symbol"] == "url_for" and c["symbol_type"] == "function")
print("\nSample chunk metadata:")
print(json.dumps({k: v for k, v in sample.items() if k != "content"}, indent=2))
print("\nFirst lines of its content:")
print("\n".join(sample["content"].splitlines()[:4]))