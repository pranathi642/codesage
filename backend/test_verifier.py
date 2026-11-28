from app.services.evidence_verifier import check_citations, extract_citations

chunks = [{"file_path": "src/app.py", "start_line": 10, "end_line": 30}]
answer = (
    "A is true [src/app.py:12-20]. B is true [src/app.py:50-60]. "
    "C is true [src/ghost.py:1-5, src/app.py:10-30]."
)

checked, locations = check_citations(extract_citations(answer), chunks)
for c in checked:
    print(f"{c['file_path']}:{c['start_line']}-{c['end_line']}  ->  {c['status']}")
print("supporting locations:", locations)