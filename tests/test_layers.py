"""The layers only import downwards. ROADMAP.md R5.

facts → computation → the SEE → tools → server. It held by care; this makes it a
rule. Imports inside functions count: they are how a cycle hides.
"""

import ast
from pathlib import Path

import pytest

PACKAGE = "lismore_da_mcp"
SRC = Path(__file__).resolve().parent.parent / "src"

# Settings and logging, which know nothing about planning.
BASE = {"config", "observability"}
# Registration, transports and wiring.
PLUMBING = {"registry", "app", "instructions", "transport", "server"}

# Each layer, and what it may import from.
MAY_IMPORT = {
    "base": {"base"},
    "data": {"data"},
    "domain": {"base", "data", "domain"},
    "see": {"base", "data", "domain", "see"},
    "tools": {"base", "data", "domain", "see", "registry"},
    "registry": set(),
    "instructions": {"data"},
    "app": {"instructions"},
    "transport": {"app", "base", "domain"},
    "server": {"app", "base", "data", "domain", "see", "tools", "registry", "transport"},
}

# search.py asks the index which pages to score, and index.py builds itself from
# search.py's documents. One pair, known, and no reason to add a second.
KNOWN_CYCLES = {frozenset({"index", "search"})}


def _modules():
    return {".".join(p.relative_to(SRC / PACKAGE).with_suffix("").parts).removesuffix(".__init__"): p
            for p in (SRC / PACKAGE).rglob("*.py") if p.parent != SRC / PACKAGE or p.stem != "__init__"}


MODULES = _modules()


def _layer(module):
    top = module.split(".")[0]
    if top in ("data", "see", "tools"):
        return top
    if top in BASE:
        return "base"
    return top if top in PLUMBING else "domain"


def _imports(module):
    found = set()
    for node in ast.walk(ast.parse(MODULES[module].read_text())):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [f"{node.module}.{a.name}" for a in node.names] + [node.module]
        else:
            continue
        found |= {n.removeprefix(PACKAGE + ".") for n in names if n.startswith(PACKAGE + ".")}
    return {n for n in found if n in MODULES} - {module}


@pytest.mark.parametrize("module", sorted(MODULES))
def test_imports_only_go_down(module):
    allowed = MAY_IMPORT[_layer(module)]
    # tools/__init__.py imports every tool to register it.
    if module == "tools":
        allowed = allowed | {"tools"}
    wrong = {i for i in _imports(module) if _layer(i) not in allowed}
    assert not wrong, f"{module} ({_layer(module)}) may not import {sorted(wrong)}"


def test_no_new_cycles():
    graph = {m: _imports(m) for m in MODULES}

    def reach(start):
        seen, todo = set(), [start]
        while todo:
            for nxt in graph[todo.pop()] - seen:
                seen.add(nxt)
                todo.append(nxt)
        return seen

    reached = {m: reach(m) for m in MODULES}
    cycles = {frozenset(x for x in MODULES if x in reached[m] and m in reached[x])
              for m in MODULES if m in reached[m]}
    assert cycles == KNOWN_CYCLES


def test_only_tools_and_the_server_speak_mcp():
    """The SDK's types stop at the tools, so its next major is a change to them alone."""
    speakers = {m for m, p in MODULES.items()
                if any(isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "mcp"
                       or isinstance(n, ast.Import) and any(a.name.split(".")[0] == "mcp" for a in n.names)
                       for n in ast.walk(ast.parse(p.read_text())))}
    assert {_layer(m) for m in speakers} <= {"tools", "registry", "app", "transport", "server"}
