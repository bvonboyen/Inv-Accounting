from pathlib import Path
import subprocess
import ast

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "generated"
SRC = ROOT / "src"

DOCS.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------

def write(path, content):
    path.write_text(
        "# ⚠️ AUTO-GENERATED — DO NOT EDIT\n\n" + content.strip() + "\n",
        encoding="utf-8",
    )


def extract_imports(pyfile: Path):
    """Return (external_imports, internal_imports) for a Python file."""
    external, internal = set(), set()

    try:
        tree = ast.parse(pyfile.read_text(encoding="utf-8"))
    except SyntaxError:
        return [], []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                mod = n.name.split(".")[0]
                if mod.startswith("inv_accounting"):
                    internal.add(mod)
                else:
                    external.add(mod)

        elif isinstance(node, ast.ImportFrom):
            if node.module:
                mod = node.module.split(".")[0]
                if mod.startswith("inv_accounting"):
                    internal.add(mod)
                else:
                    external.add(mod)

    return sorted(external), sorted(internal)


def extract_docstring(pyfile: Path):
    try:
        tree = ast.parse(pyfile.read_text(encoding="utf-8"))
        return ast.get_docstring(tree) or ""
    except SyntaxError:
        return ""


# ---------------------------------------------------------------------
# repo_index.md  (pure file inventory)
# ---------------------------------------------------------------------

lines = ["## Repository structure\n"]
for p in sorted(SRC.rglob("*")):
    if p.is_file():
        lines.append(f"- `{p.relative_to(ROOT)}`")

write(DOCS / "repo_index.md", "\n".join(lines))

# ---------------------------------------------------------------------
# file_index.md  (imports + purpose summary)
# ---------------------------------------------------------------------

lines = ["## File index\n"]

for pyfile in sorted(SRC.rglob("*.py")):
    rel = pyfile.relative_to(ROOT)
    doc = extract_docstring(pyfile)
    external, internal = extract_imports(pyfile)

    lines.append(f"### `{rel}`")

    if doc:
        first_line = doc.strip().splitlines()[0]
        lines.append(f"Purpose: {first_line}")

    if external:
        lines.append("External imports:")
        for e in external:
            lines.append(f"- {e}")

    if internal:
        lines.append("Internal imports:")
        for i in internal:
            lines.append(f"- {i}")

    lines.append("")  # spacing

write(DOCS / "file_index.md", "\n".join(lines))

# ---------------------------------------------------------------------
# todo_index.md  (TODO / FIXME from code)
# ---------------------------------------------------------------------

result = subprocess.run(
    ["rg", "TODO|FIXME", "src"],
    capture_output=True,
    text=True,
)

write(DOCS / "todo_index.md", result.stdout or "No TODOs found.")

# ---------------------------------------------------------------------
# run_index.md  (pipeline runs)
# ---------------------------------------------------------------------

runs = ROOT / "out" / "runs"

if runs.exists():
    lines = ["## Runs\n"]
    for r in sorted(runs.iterdir()):
        meta = r / "run_meta.json"
        if meta.exists():
            lines.append(f"- `{r.name}`")
    write(DOCS / "run_index.md", "\n".join(lines))
else:
    write(DOCS / "run_index.md", "No runs yet.")
