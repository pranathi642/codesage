import sys

from app.services.hybrid_search import hybrid_search
from app.services.vector_store import search_semantic

REPO_ID = "pallets__flask"
query = sys.argv[1]


def show(hit, extra=""):
    where = f"{hit['file_path']}  lines {hit['start_line']}-{hit['end_line']}"
    print(f"  {where:<55} [{hit['symbol_type']}] {hit['symbol']} {extra}")


print("SEMANTIC ONLY:")
for h in search_semantic(REPO_ID, query, top_k=5):
    show(h)

print("\nHYBRID (semantic + keyword + symbol, fused with RRF):")
for h in hybrid_search(REPO_ID, query, top_k=5):
    show(h, "found_by=" + "+".join(h["found_by"]))