import sys

from app.services.answer_generator import generate_answer
from app.services.hybrid_search import hybrid_search

REPO_ID = "pallets__flask"
question = sys.argv[1]

chunks = hybrid_search(REPO_ID, question, top_k=8)
answer = generate_answer(question, chunks)

print("\nANSWER:\n")
print(answer)
print("\nEVIDENCE GIVEN TO THE MODEL:")
for c in chunks:
    print(f"  {c['file_path']}:{c['start_line']}-{c['end_line']}  [{c['symbol_type']}] {c['symbol']}")