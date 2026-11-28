import re

from rank_bm25 import BM25Okapi

from app.services.vector_store import get_all_chunks, search_semantic

RRF_K = 60        # smoothing constant from the RRF formula
CANDIDATES = 20   # how many results each search path contributes before fusion

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
QUESTION_WORDS = {"the", "a", "an", "is", "are", "how", "does", "do", "what",
                  "where", "which", "in", "of", "to", "and", "for", "this", "it"}


def tokenize(text: str, drop_question_words: bool = False) -> list[str]:
    """Split code/text into search tokens.
    `generateToken` -> generatetoken, generate, token
    `url_for`       -> url_for, url, for
    """
    tokens = []
    for word in WORD.findall(text):
        tokens.append(word.lower())
        parts = [p.lower() for p in CAMEL.findall(word)]
        if len(parts) > 1:
            tokens.extend(parts)
    if drop_question_words:
        tokens = [t for t in tokens if t not in QUESTION_WORDS]
    return tokens


def _searchable_text(chunk: dict) -> str:
    return f"{chunk['file_path']} {chunk['parent']} {chunk['symbol']} {chunk['content']}"


class KeywordIndex:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.bm25 = BM25Okapi([tokenize(_searchable_text(c)) for c in chunks])
        # symbol name (lowercase) -> positions of chunks defining it
        self.by_symbol: dict[str, list[int]] = {}
        for i, c in enumerate(chunks):
            if c["symbol_type"] in ("function", "method", "class"):
                                self.by_symbol.setdefault(c["symbol"], []).append(i)


_indexes: dict[str, KeywordIndex] = {}


def get_index(repo_id: str) -> KeywordIndex:
    """Build the keyword index once per repository, then reuse it."""
    if repo_id not in _indexes:
        _indexes[repo_id] = KeywordIndex(get_all_chunks(repo_id))
    return _indexes[repo_id]


def search_keyword(repo_id: str, query: str, top_k: int = CANDIDATES) -> list[dict]:
    index = get_index(repo_id)
    scores = index.bm25.get_scores(tokenize(query, drop_question_words=True))
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
    return [index.chunks[i] for i in ranked if scores[i] > 0]


def _is_test_path(path: str) -> bool:
    p = path.lower()
    name = p.rsplit("/", 1)[-1]
    return (
        "/tests/" in "/" + p
        or "/test/" in "/" + p
        or name.startswith("test_")
        or ".test." in name
        or ".spec." in name
    )


def _looks_like_identifier(word: str, query: str) -> bool:
    """Plain lowercase words ('flask', 'session') are ambiguous. Names such as
    send_file, getUser, Flask or abort( are clearly meant as identifiers."""
    return "_" in word or any(ch.isupper() for ch in word) or f"{word}(" in query


def search_symbol(repo_id: str, query: str, limit: int = 5) -> list[dict]:
    """If the question contains an exact function/class name, return its definition."""
    index = get_index(repo_id)
    hits, seen = [], set()
    for word in WORD.findall(query):
        if len(word) < 3 or not _looks_like_identifier(word, query):
            continue
        for i in index.by_symbol.get(word, []):   # exact, case-sensitive match
            if i not in seen:
                seen.add(i)
                hits.append(index.chunks[i])
    hits.sort(key=lambda c: _is_test_path(c["file_path"]))
    return hits[:limit]


def hybrid_search(repo_id: str, query: str, top_k: int = 6) -> list[dict]:
    """Run all three searches and merge them with Reciprocal Rank Fusion."""
    result_lists = {
        "semantic": search_semantic(repo_id, query, CANDIDATES),
        "keyword": search_keyword(repo_id, query),
        "symbol": search_symbol(repo_id, query),
    }

    fused: dict[str, dict] = {}
    for source, hits in result_lists.items():
        for rank, hit in enumerate(hits, start=1):
            entry = fused.setdefault(hit["id"], {"chunk": hit, "score": 0.0, "found_by": []})
            entry["score"] += 1 / (RRF_K + rank)   # the RRF formula
            entry["found_by"].append(source)

    # Heuristic: unless the user asks about tests, push test files down a bit
    if "test" not in query.lower():
        for entry in fused.values():
            if _is_test_path(entry["chunk"]["file_path"]):
                entry["score"] *= 0.6

    ranked = sorted(fused.values(), key=lambda e: e["score"], reverse=True)[:top_k]
    return [{**e["chunk"], "rrf_score": e["score"], "found_by": e["found_by"]} for e in ranked]


def reset_index(repo_id: str) -> None:
    """Forget the cached keyword index (call after a repository is re-indexed)."""
    _indexes.pop(repo_id, None)