import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
# Optional backup models, comma separated, used if the main one stays unavailable
FALLBACK_MODELS = [
    m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",") if m.strip()
]
_client = None

SYSTEM_PROMPT = """You are CodeSage, an assistant that helps developers understand a codebase.
Answer the question using ONLY the code evidence provided.

Rules:
1. Never invent files, functions, classes or behaviour that are not in the evidence.
2. After every claim, cite the evidence like [path/to/file.py:12-30], using the file path
   and the line numbers shown in the evidence. Cite the narrowest line range that supports the claim.
3. Separate what the code directly shows from what you infer. Start any inference with "Likely:".
4. If the evidence is not enough to answer the question, begin your answer with exactly
   "INSUFFICIENT EVIDENCE:" and then say plainly what is missing. Do not guess.
   Use this marker only when you cannot answer the question from the evidence.
5. Write for a developer new to the project: short paragraphs, plain language,
   and short bullet lists when explaining steps."""


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing. Add it to backend/.env")
        _client = genai.Client(api_key=api_key)
    return _client


def _format_evidence(chunks: list[dict]) -> str:
    """Show each chunk with its real line numbers so the model can cite exact lines."""
    blocks = []
    for number, c in enumerate(chunks, start=1):
        name = f"{c['parent']}.{c['symbol']}" if c["parent"] else c["symbol"]
        header = (
            f"[Evidence {number}] File: {c['file_path']} | "
            f"Lines {c['start_line']}-{c['end_line']} | {c['symbol_type']}: {name}"
        )
        numbered = "\n".join(
            f"{c['start_line'] + i} | {line}"
            for i, line in enumerate(c["content"].splitlines())
        )
        blocks.append(f"{header}\n{numbered}")
    return "\n\n".join(blocks)


def call_gemini(prompt: str, config: types.GenerateContentConfig, attempts: int = 4) -> str:
    """Call Gemini with retries and model fallback (shared by answering and verification)."""
    last_error = None
    for model in [MODEL] + FALLBACK_MODELS:
        for attempt in range(attempts):
            try:
                response = _get_client().models.generate_content(
                    model=model, contents=prompt, config=config
                )
                return response.text or ""
            except errors.ServerError as error:       # 5xx: Google is overloaded
                last_error = error
            except errors.ClientError as error:
                if error.code == 429:                 # rate limit: wait and retry
                    last_error = error
                elif error.code == 404:               # model name unavailable: try the next model
                    last_error = error
                    break
                else:
                    raise                             # real mistakes should show up
            wait = 3 * (attempt + 1)
            print(f"  Gemini busy ({last_error.code}), retrying in {wait}s...")
            time.sleep(wait)

    raise RuntimeError(f"Gemini is not available right now. Last error: {last_error}")


def generate_answer(question: str, chunks: list[dict]) -> str:
    prompt = f"EVIDENCE:\n\n{_format_evidence(chunks)}\n\nQUESTION: {question}"
    config = types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.2)
    return call_gemini(prompt, config)