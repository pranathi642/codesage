from pathlib import Path

from app.services.code_parser import parse_file

MAX_CHUNK_LINES = 80       # longest chunk we allow
OVERLAP_LINES = 5          # lines repeated between pieces of a split chunk
CLASS_PREVIEW_LINES = 40   # a class chunk holds only its top part (methods are separate chunks)
PARSEABLE_LANGUAGES = {"python", "javascript"}


def _make_chunk(repo, file_path, language, symbol, symbol_type, parent, start, end, content):
    return {
        "id": f"{repo}:{file_path}:{start}-{end}:{symbol}",
        "repository": repo,
        "file_path": file_path,
        "language": language,
        "symbol": symbol,
        "symbol_type": symbol_type,
        "parent": parent,
        "start_line": start,
        "end_line": end,
        "content": content,
    }


def _split_lines(lines: list[str], first_line_number: int):
    """Cut a long list of lines into overlapping windows, yielding (start, end, text)."""
    step = MAX_CHUNK_LINES - OVERLAP_LINES
    for offset in range(0, len(lines), step):
        piece = lines[offset: offset + MAX_CHUNK_LINES]
        start = first_line_number + offset
        yield start, start + len(piece) - 1, "\n".join(piece)
        if offset + MAX_CHUNK_LINES >= len(lines):
            break


def chunk_file(repo: str, file_path: str, language: str, source: str) -> list[dict]:
    chunks = []
    source_lines = source.splitlines()
    symbols = []

    if language in PARSEABLE_LANGUAGES:
        parsed = parse_file(source, language)
        symbols = parsed["symbols"]

        # One chunk holding the file's import block (answers "does this use bcrypt?")
        if parsed["imports"]:
            first = min(i["start_line"] for i in parsed["imports"])
            last = max(i["end_line"] for i in parsed["imports"])
            last = min(last, first + MAX_CHUNK_LINES - 1)
            chunks.append(_make_chunk(
                repo, file_path, language, "(imports)", "imports", None,
                first, last, "\n".join(source_lines[first - 1: last]),
            ))

    for s in symbols:
        lines = s["content"].splitlines()

        if s["symbol_type"] == "class":
            # Only the class header and first lines: docstring, attributes, __init__ start
            lines = lines[:CLASS_PREVIEW_LINES]
            end = s["start_line"] + len(lines) - 1
            chunks.append(_make_chunk(
                repo, file_path, language, s["symbol"], "class", s["parent"],
                s["start_line"], end, "\n".join(lines),
            ))
        else:
            # Functions and methods: one chunk each; split only if very long
            for start, end, text in _split_lines(lines, s["start_line"]):
                chunks.append(_make_chunk(
                    repo, file_path, language, s["symbol"], s["symbol_type"], s["parent"],
                    start, end, text,
                ))

    # Files with no functions/classes (docs, configs, plain scripts): cut into line windows
    if not symbols:
        for start, end, text in _split_lines(source_lines, 1):
            if text.strip():
                chunks.append(_make_chunk(
                    repo, file_path, language, Path(file_path).name, "file_section", None,
                    start, end, text,
                ))

    return chunks


def chunk_repository(repo: str, local_path: str, files: list[dict]) -> list[dict]:
    """Chunk every file the scanner selected."""
    all_chunks = []
    root = Path(local_path)
    for f in files:
        source = (root / f["path"]).read_text(encoding="utf-8", errors="ignore")
        all_chunks.extend(chunk_file(repo, f["path"], f["language"], source))
    return all_chunks