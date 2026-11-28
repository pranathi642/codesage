import re

from google.genai import types
from pydantic import BaseModel

from app.services.answer_generator import _format_evidence, call_gemini

BRACKET = re.compile(r"\[([^\[\]]+)\]")
CITATION = re.compile(r"([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+):(\d+)(?:-(\d+))?")


# ---------- Layer 1: deterministic citation check (no AI involved) ----------

def extract_citations(answer: str) -> list[dict]:
    """Find every [path:start-end] citation, including several inside one bracket."""
    found, seen = [], set()
    for group in BRACKET.findall(answer):
        for path, start, end in CITATION.findall(group):
            start_line = int(start)
            end_line = int(end) if end else start_line
            key = (path, start_line, end_line)
            if key not in seen:
                seen.add(key)
                found.append({"file_path": path, "start_line": start_line, "end_line": end_line})
    return found


def check_citations(citations: list[dict], chunks: list[dict]) -> tuple[list[dict], int]:
    """Is each cited file and line range really inside the evidence we gave the model?"""
    ranges_by_file: dict[str, list[tuple[int, int]]] = {}
    for c in chunks:
        ranges_by_file.setdefault(c["file_path"], []).append((c["start_line"], c["end_line"]))

    checked, supporting = [], set()
    for cit in citations:
        ranges = ranges_by_file.get(cit["file_path"])
        if ranges is None:
            status = "unknown_file"          # the file was never in the evidence
        else:
            match = next(
                ((s, e) for s, e in ranges if s <= cit["start_line"] and cit["end_line"] <= e),
                None,
            )
            if match:
                status = "verified"
                supporting.add((cit["file_path"], match))
            else:
                status = "out_of_range"      # right file, but lines we never showed the model
        checked.append({**cit, "status": status})
    return checked, len(supporting)


# ---------- Layer 2: claim-by-claim check by a second LLM call ----------

class ClaimCheck(BaseModel):
    claim: str
    verdict: str   # supported | partial | unsupported
    note: str


class VerificationReport(BaseModel):
    answer_declines: bool
    claims: list[ClaimCheck]


VERIFIER_PROMPT = """You are a strict fact-checker for answers about source code.
You receive CODE EVIDENCE and an ANSWER that was written from it.
List the most important factual claims the answer makes about the code (at most 10) and judge
each claim ONLY against the evidence:
- supported: the evidence directly shows it
- partial: the evidence shows only part of it, or only implies it
- unsupported: the evidence does not show it, or contradicts it
Set answer_declines to true if the answer mainly says the evidence is not enough to answer.
Do not judge how useful the answer is, and ignore citation formatting.
Keep each claim and each note under 25 words."""


def verify_claims(answer: str, chunks: list[dict]) -> dict | None:
    """Returns None if the check could not run (so the caller can degrade gracefully)."""
    prompt = f"CODE EVIDENCE:\n\n{_format_evidence(chunks)}\n\nANSWER TO CHECK:\n{answer}"
    config = types.GenerateContentConfig(
        system_instruction=VERIFIER_PROMPT,
        temperature=0,
        response_mime_type="application/json",
        response_schema=VerificationReport,
    )
    try:
        text = call_gemini(prompt, config, attempts=2)
        report = VerificationReport.model_validate_json(text)
    except Exception as error:
        print(f"  Claim check skipped: {error}")
        return None

    verdicts = [c.verdict.strip().lower() for c in report.claims]
    return {
        "checked": True,
        "answer_declines": report.answer_declines,
        "supported": verdicts.count("supported"),
        "partial": verdicts.count("partial"),
        "unsupported": verdicts.count("unsupported"),
        "details": [c.model_dump() for c in report.claims],
    }


# ---------- Turning the results into a transparent label ----------

def assess(checked: list[dict], supporting_locations: int, claims: dict | None,
           declined: bool = False) -> dict:
    total = len(checked)
    verified = sum(1 for c in checked if c["status"] == "verified")
    invalid = total - verified

    claims_ok = claims is not None
    unsupported = claims["unsupported"] if claims_ok else 0
    partial = claims["partial"] if claims_ok else 0
    declined = declined or (claims_ok and claims["answer_declines"])

    reasons = []
    if declined:
        label = "declined"
        reasons.append("The answer says the repository does not contain enough information.")
    elif total == 0:
        label = "weak"
        reasons.append("The answer contains no source citations.")
    elif verified == 0 or invalid / total > 0.3 or unsupported >= 2:
        label = "weak"
    elif invalid or unsupported or partial or not claims_ok:
        label = "moderate"
    else:
        label = "strong"

    if total:
        reasons.append(f"{verified} of {total} citations point to code that was actually retrieved.")
    if invalid:
        reasons.append(f"{invalid} citation(s) point to files or lines outside the retrieved code.")
    if claims_ok:
        n = claims["supported"] + partial + unsupported
        reasons.append(f"Claim check: {claims['supported']} supported, {partial} partial, "
                       f"{unsupported} unsupported (of {n} claims).")
    elif not declined:
        reasons.append("The claim-by-claim check was unavailable, so confidence is capped at moderate.")

    return {
        "label": label,
        "reasons": reasons,
        "citations": {
            "total": total, "verified": verified, "invalid": invalid,
            "supporting_locations": supporting_locations, "details": checked,
        },
        "claims": claims if claims_ok else {"checked": False},
    }


DECLINE_MARKER = "INSUFFICIENT EVIDENCE"


def verify_answer(answer: str, chunks: list[dict]) -> dict:
    # Deterministic signal: the model was told to start a refusal with this exact marker
    declined = answer.strip().upper().startswith(DECLINE_MARKER)

    citations = extract_citations(answer)
    checked, locations = check_citations(citations, chunks)
    # A refusal makes no factual claims about the code, so skip the second Gemini call
    claims = None if declined else verify_claims(answer, chunks)
    return assess(checked, locations, claims, declined)