from app.database import update_repository
from app.services.chunker import chunk_repository
from app.services.github_loader import clone_repository
from app.services.hybrid_search import reset_index
from app.services.repo_scanner import scan_repository
from app.services.vector_store import index_chunks


def index_repository(repo_id: str, url: str) -> None:
    """The full ingestion pipeline. Runs in the background and reports progress to SQLite."""
    try:
        update_repository(repo_id, status="cloning", status_detail="Downloading repository...")
        repo = clone_repository(url)

        update_repository(repo_id, status="scanning", status_detail="Selecting source files...")
        scan = scan_repository(repo["local_path"])

        update_repository(repo_id, status="chunking", status_detail="Parsing code into chunks...")
        chunks = chunk_repository(repo_id, repo["local_path"], scan["files"])
        if not chunks:
            raise ValueError("No supported source files were found in this repository.")

        update_repository(
            repo_id, status="embedding",
            status_detail=f"Embedding {len(chunks)} code chunks (this is the slow part)...",
        )
        index_chunks(repo_id, chunks)
        reset_index(repo_id)   # throw away any old cached keyword index

        update_repository(
            repo_id, status="ready", status_detail="Ready for questions",
            file_count=len(scan["files"]), chunk_count=len(chunks),
            languages=scan["languages"], readme=scan["readme"],
        )
    except Exception as error:
        update_repository(repo_id, status="failed", status_detail="Indexing failed", error=str(error))