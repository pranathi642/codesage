import tree_sitter_javascript as tsjavascript
import tree_sitter_python as tspython
from tree_sitter import Language, Parser

PARSERS = {
    "python": Parser(Language(tspython.language())),
    "javascript": Parser(Language(tsjavascript.language())),
}

# In JS, `const add = (a, b) => a + b` is a function stored in a variable
FUNCTION_VALUE_TYPES = {"arrow_function", "function_expression", "function"}


def parse_file(source: str, language: str) -> dict:
    """Return the functions, classes, methods and imports found in one file."""
    parser = PARSERS.get(language)
    if parser is None:
        return {"symbols": [], "imports": []}

    tree = parser.parse(source.encode("utf-8"))
    symbols, imports = [], []
    _walk(tree.root_node, symbols, imports, parent=None)
    return {"symbols": symbols, "imports": imports}


def _text(node) -> str:
    return node.text.decode("utf-8")


def _make_symbol(name, symbol_type, node, parent, outer=None) -> dict:
    # `outer` is the wrapper node that includes decorators (Python's @something lines).
    # If it exists we measure the symbol from the first decorator, not from `def`.
    span = outer or node
    return {
        "symbol": name,
        "symbol_type": symbol_type,
        "parent": parent,
        "start_line": span.start_point[0] + 1,
        "end_line": span.end_point[0] + 1,
        "content": _text(span),
    }


def _walk(node, symbols: list, imports: list, parent, outer=None) -> None:
    kind = node.type

    # Imports now remember where they are, so we can cite them
    if kind in ("import_statement", "import_from_statement"):
        imports.append({
            "start_line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
            "text": _text(node).strip(),
        })
        return

    # Python: a function or class with decorators is wrapped in this node.
    # We unwrap it, but remember the wrapper so the line range includes the decorators.
    if kind == "decorated_definition":
        definition = node.child_by_field_name("definition")
        if definition is not None:
            _walk(definition, symbols, imports, parent, outer=node)
        return

    if kind in ("function_definition", "function_declaration", "method_definition"):
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            symbol_type = "method" if parent else "function"
            symbols.append(_make_symbol(_text(name_node), symbol_type, node, parent, outer))
        return

    if kind in ("class_definition", "class_declaration"):
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            class_name = _text(name_node)
            symbols.append(_make_symbol(class_name, "class", node, parent, outer))
            for child in node.children:
                _walk(child, symbols, imports, parent=class_name)
        return

    if kind in ("lexical_declaration", "variable_declaration"):
        found = False
        for declarator in node.children:
            if declarator.type != "variable_declarator":
                continue
            name_node = declarator.child_by_field_name("name")
            value_node = declarator.child_by_field_name("value")
            if name_node and value_node and value_node.type in FUNCTION_VALUE_TYPES:
                symbols.append(_make_symbol(_text(name_node), "function", node, parent))
                found = True
        if found:
            return

    for child in node.children:
        _walk(child, symbols, imports, parent)