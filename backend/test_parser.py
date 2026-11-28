import sys
from pathlib import Path

from app.services.code_parser import parse_file

path = Path(sys.argv[1])
language = "python" if path.suffix == ".py" else "javascript"
result = parse_file(path.read_text(encoding="utf-8"), language)

print(f"Imports found: {len(result['imports'])}")
for s in result["symbols"]:
    owner = f"{s['parent']}." if s["parent"] else ""
    print(f"{s['symbol_type']:<9} {owner + s['symbol']:<35} lines {s['start_line']}-{s['end_line']}")