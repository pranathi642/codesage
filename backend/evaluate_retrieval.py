from app.services.hybrid_search import hybrid_search, search_keyword
from app.services.vector_store import get_all_chunks, search_semantic

REPO_ID = "pallets__flask"
K = 10  # we look at the top 10 results of each method

F = "src/flask/"  # prefix, to keep the list short

# (question type, question, files that contain the answer)
QUESTIONS = [
    # --- exact identifier questions ---
    ("identifier", "where is make_response implemented", [F + "helpers.py", F + "app.py"]),
    ("identifier", "where is get_flashed_messages defined", [F + "helpers.py"]),
    ("identifier", "where is the Blueprint class defined", [F + "blueprints.py", F + "sansio/blueprints.py"]),
    ("identifier", "where is jsonify implemented", [F + "json/__init__.py", F + "json/provider.py"]),
    ("identifier", "where is the FlaskClient class defined", [F + "testing.py"]),
    ("identifier", "where is url_for defined", [F + "helpers.py", F + "app.py"]),
    ("identifier", "where is MethodView defined", [F + "views.py"]),
    ("identifier", "where is ScriptInfo defined", [F + "cli.py"]),
    # --- conceptual questions (plain words, no code names) ---
    ("conceptual", "how does flask log errors that happen while handling a request", [F + "logging.py", F + "app.py"]),
    ("conceptual", "how does flask match an incoming url to a view function", [F + "app.py", F + "ctx.py", F + "sansio/app.py"]),
    ("conceptual", "how does flask handle an exception raised inside a view", [F + "app.py"]),
    ("conceptual", "how can configuration be loaded from a file or an environment variable", [F + "config.py"]),
    ("conceptual", "how does the command line tool find the flask application to run", [F + "cli.py"]),
    ("conceptual", "how does the test client send fake requests to the app", [F + "testing.py"]),
    ("conceptual", "how does flask make the current request available as a global variable", [F + "globals.py", F + "ctx.py"]),
    ("conceptual", "how does flask send a file to the browser with caching headers", [F + "helpers.py", F + "app.py", F + "blueprints.py"]),
    # --- mixed questions (a code name plus a description) ---
    ("mixed", "what does the abort function do", [F + "helpers.py"]),
    ("mixed", "how does render_template render a template with the app context", [F + "templating.py"]),
    ("mixed", "how does stream_with_context keep the request context alive", [F + "helpers.py"]),
    ("mixed", "what is the g object and where is it defined", [F + "globals.py", F + "ctx.py"]),
]

KINDS = ["identifier", "conceptual", "mixed"]

METHODS = {
    "semantic only": lambda q: search_semantic(REPO_ID, q, K),
    "keyword only (BM25)": lambda q: search_keyword(REPO_ID, q, K),
    "hybrid (ours)": lambda q: hybrid_search(REPO_ID, q, K),
}


def first_hit_rank(results: list[dict], gold: list[str]):
    """Position (1-based) of the first result that comes from a correct file, or None."""
    for rank, hit in enumerate(results, start=1):
        if hit["file_path"] in gold:
            return rank
    return None


def summarize(rows):
    """rows = list of (kind, question, rank). Returns Hit@1, Hit@5, MRR."""
    n = len(rows)
    hit1 = sum(1 for _, _, r in rows if r == 1) / n
    hit5 = sum(1 for _, _, r in rows if r is not None and r <= 5) / n
    mrr = sum((1 / r) if r else 0 for _, _, r in rows) / n
    return hit1, hit5, mrr


def main():
    # Safety check: every "correct file" must exist in the index, otherwise the test is unfair
    indexed = {c["file_path"] for c in get_all_chunks(REPO_ID)}
    missing = sorted({g for _, _, golds in QUESTIONS for g in golds if g not in indexed})
    if missing:
        print("WARNING: these correct-answer files are not in the index (check the paths):")
        for path in missing:
            print("  ", path)
        print()

    results = {name: [] for name in METHODS}
    for kind, question, gold in QUESTIONS:
        for name, search in METHODS.items():
            results[name].append((kind, question, first_hit_rank(search(question), gold)))

    print(f"Questions: {len(QUESTIONS)}   Repository: {REPO_ID}\n")

    print(f"{'Method':<22}{'Hit@1':>8}{'Hit@5':>8}{'MRR@10':>9}")
    for name, rows in results.items():
        hit1, hit5, mrr = summarize(rows)
        print(f"{name:<22}{hit1:>8.2f}{hit5:>8.2f}{mrr:>9.2f}")

    print("\nHit@5 by question type:")
    print(f"{'Method':<22}" + "".join(f"{kind:>12}" for kind in KINDS))
    for name, rows in results.items():
        cells = ""
        for kind in KINDS:
            subset = [r for r in rows if r[0] == kind]
            cells += f"{summarize(subset)[1]:>12.2f}"
        print(f"{name:<22}{cells}")

    print("\nQuestions where hybrid had no correct file in its top 5:")
    missed = [(q, r) for _, q, r in results["hybrid (ours)"] if r is None or r > 5]
    if not missed:
        print("  none")
    for question, rank in missed:
        where = f"first correct result at rank {rank}" if rank else f"not in the top {K}"
        print(f"  - {question}  ({where})")


if __name__ == "__main__":
    main()