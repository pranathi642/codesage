# CodeSage

**An intelligent codebase comprehension and developer onboarding system.**
Paste a public GitHub repository URL, ask questions about the code, and follow a personalised learning path. Answers cite real files and line numbers, and every answer is checked against the code it was written from.

## Features
- **Hybrid RAG:** semantic search (embeddings) + keyword search (BM25) + exact symbol lookup, merged with Reciprocal Rank Fusion.
- **Syntax-aware chunking:** Tree-sitter splits Python and JavaScript into whole functions, classes and methods.
- **Cited answers:** every claim points to `file:lines`, and each citation is clickable and shows the code.
- **Evidence verification:** deterministic citation checks plus an LLM claim check produce a label (strong / moderate / weak / not enough evidence).
- **Guided onboarding:** repository overview, a roadmap for beginner, intermediate or experienced developers, saved progress, lessons and quizzes.
- **User accounts:** register and sign in; each user sees only the repositories they added and has their own onboarding progress.

## Architecture
React (Vite) -> FastAPI -> ingestion pipeline (GitHub clone, file filter, Tree-sitter, chunker) -> ChromaDB (vectors) + BM25 and symbol index -> hybrid retrieval -> Gemini (answers, overview, roadmap, lessons) -> evidence verifier. SQLite stores user accounts, repository status, overviews and onboarding progress.

## Tech stack
Python, FastAPI, Tree-sitter, sentence-transformers (all-MiniLM-L6-v2), ChromaDB, rank-bm25, Google Gemini API, SQLite, React, Vite.

## Run it locally
Requirements: Python 3.12, Node.js, Git, a Gemini API key.

**Backend**
```
cd backend
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      (then put your Gemini key in .env)
python -c "import secrets; print(secrets.token_hex(32))"      (paste the output as JWT_SECRET in .env)
uvicorn app.main:app --reload --reload-dir app
```

**Frontend**
```
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## Limitations
Python and JavaScript are parsed syntactically (other file types are split into line windows). Config files such as `.toml` and `requirements.txt` are not indexed. Public repositories only. Accounts are basic: email and password only, with no email verification, password reset or login rate limiting. The sign-in token is kept in the browser's local storage. The claim check is a second LLM's judgement, not proof. Retrieval quality has been tested manually, not benchmarked.