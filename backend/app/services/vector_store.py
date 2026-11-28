import re
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

# The vector database is saved to disk here: backend/chroma_db/
CHROMA_DIR = Path(__file__).resolve().parents[2] / "chroma_db"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
_model = None


def get_model() -> SentenceTransformer:
    """Load the embedding model once, then reuse it (loading is slow)."""
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
        _model.max_seq_length = 512  # default is 256; code chunks are long
    return _model


def collection_name(repo_id: str) -> str:
    """Chroma has strict naming rules, so we clean the repo id."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", repo_id)
    return f"repo_{cleaned}"[:63].rstrip("_-")


def _embedding_text(chunk: dict) -> str:
    """Text we embed = a small context header + the code itself."""
    header = f"File: {chunk['file_path']}"
    if chunk["parent"]:
        header += f" | Class: {chunk['parent']}"
    header += f" | {chunk['symbol_type']}: {chunk['symbol']}"
    return header + "\n" + chunk["content"]


def index_chunks(repo_id: str, chunks: list[dict]) -> None:
    """Embed every chunk and store it in ChromaDB (replaces any older index)."""
    name = collection_name(repo_id)
    try:
        _client.delete_collection(name)
    except Exception:
        pass  # collection didn't exist yet
    collection = _client.create_collection(name)

    model = get_model()
    batch_size = 64
    for i in range(0, len(chunks), batch_size):
        part = chunks[i: i + batch_size]
        embeddings = model.encode(
            [_embedding_text(c) for c in part], normalize_embeddings=True
        ).tolist()
        collection.add(
            ids=[c["id"] for c in part],
            embeddings=embeddings,
            documents=[c["content"] for c in part],
            metadatas=[
                {
                    "repository": c["repository"],
                    "file_path": c["file_path"],
                    "language": c["language"],
                    "symbol": c["symbol"],
                    "symbol_type": c["symbol_type"],
                    "parent": c["parent"] or "",  # Chroma can't store None
                    "start_line": c["start_line"],
                    "end_line": c["end_line"],
                }
                for c in part
            ],
        )
        print(f"  embedded {min(i + batch_size, len(chunks))}/{len(chunks)}")


def search_semantic(repo_id: str, query: str, top_k: int = 5) -> list[dict]:
    """Find the chunks whose meaning is closest to the question."""
    collection = _client.get_collection(collection_name(repo_id))
    query_embedding = get_model().encode([query], normalize_embeddings=True).tolist()
    result = collection.query(query_embeddings=query_embedding, n_results=top_k)

    hits = []
    for chunk_id, doc, meta, dist in zip(
        result["ids"][0], result["documents"][0],
        result["metadatas"][0], result["distances"][0],
    ):
        hits.append({"id": chunk_id, "content": doc, "distance": dist, **meta})
    return hits



def get_all_chunks(repo_id: str) -> list[dict]:
    """Read every stored chunk back out of ChromaDB (used to build the keyword index)."""
    collection = _client.get_collection(collection_name(repo_id))
    data = collection.get(include=["documents", "metadatas"])
    return [
        {"id": chunk_id, "content": doc, **meta}
        for chunk_id, doc, meta in zip(data["ids"], data["documents"], data["metadatas"])
    ]