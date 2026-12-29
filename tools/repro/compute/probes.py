"""Count reached source-level C operators and calls, independent of host elapsed time.

Clang AST discovery is needed only to audit the source-bound probe plan.
The normal build applies that plan to a private temporary copy of the core.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
FW = HERE.parents[2] / "firmware"
CORE = FW / "components/core"
PLAN = HERE / "inputs/probes.json"
CATEGORIES = ("scalar", "wide", "float", "double", "fdiv", "ddiv", "call",
              "simple", "mod", "sqrtf", "sqrt", "transcend")
LIBM = {"fabsf": "simple", "fminf": "simple", "fmaxf": "simple", "lroundf": "simple",
        "fabs": "simple", "fmodf": "mod", "sqrtf": "sqrtf", "sqrt": "sqrt",
        **{s: "transcend" for s in ("atan2f", "asinf", "sinf", "cosf", "logf", "powf", "atan2")}}
SOURCES = sorted(CORE.glob("src/*.c")) + sorted(CORE.glob("include/lr/*.h"))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def named(node):
    if "referencedDecl" in node:
        return node["referencedDecl"].get("name", "")
    return named(node["inner"][0]) if node.get("inner") else ""


def classify(n):
    k, op, children = n.get("kind"), n.get("opcode"), n.get("inner", [])
    if k == "CallExpr":
        return LIBM.get(named(children[0]), "call")
    if k == "UnaryOperator":
        if op not in ("++", "--", "-", "~", "!") or children[0].get("kind") in (
                "IntegerLiteral", "FloatingLiteral"):
            return None
    elif k not in ("BinaryOperator", "CompoundAssignOperator") or op in ("=", ","):
        return None
    types = {c.get("type", {}).get("qualType", "") for c in [n, *children]}
    if "double" in types:
        return "ddiv" if op in ("/", "/=") else "double"
    if "float" in types:
        return "fdiv" if op in ("/", "/=") else "float"
    if types & {"int64_t", "uint64_t", "long long", "unsigned long long"}:
        return "wide"
    return "scalar"


def discover(path):
    args = [os.environ.get("CLANG", "clang"), "-std=c11", "-fsyntax-only",
            "-Wno-pragma-once-outside-header", "-Xclang", "-ast-dump=json",
            "-I", str(CORE / "include"), "-x", "c", str(path)]
    ast = json.loads(subprocess.check_output(args))
    sites = []

    def visit(n):
        k = n.get("kind")
        if k in ("StaticAssertDecl", "UnaryExprOrTypeTraitExpr", "ConstantExpr"):
            return
        if k == "VarDecl" and n.get("storageClass") == "static":
            return
        category = classify(n)
        if category:
            start, end = n["range"]["begin"], n["range"]["end"]
            # Do not splice macro expansions, non-source nodes or included headers.
            if all("offset" in p and "includedFrom" not in p for p in (start, end)):
                sites.append([start["offset"], end["offset"] + end["tokLen"],
                              CATEGORIES.index(category)])
        for c in n.get("inner", ()):
            visit(c)

    for fn in ast["inner"]:
        if fn["kind"] == "FunctionDecl" and "includedFrom" not in fn["loc"]:
            for body in fn.get("inner", ()):
                if body.get("kind") == "CompoundStmt":
                    visit(body)
    return sorted(sites)


def new_plan():
    return {"categories": list(CATEGORIES),
            "files": {p.relative_to(CORE).as_posix(): {"sha256": digest(p), "sites": discover(p)}
                      for p in SOURCES}}


def validated_plan():
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    expected = {p.relative_to(CORE).as_posix(): digest(p) for p in SOURCES}
    if (list(CATEGORIES) != plan["categories"] or
            {k: v["sha256"] for k, v in plan["files"].items()} != expected):
        raise ValueError("C sources changed. Re-audit the AST probes before reuse.")
    return plan


def instrument(data, sites):
    # The comma expression preserves the original result and short-circuiting.
    # Probe state changes only inside a separate full function call.
    before, after = {}, {}
    for i, j, category in sites:
        if not 0 <= i < j <= len(data) or not 0 <= category < len(CATEGORIES):
            raise ValueError("Invalid probe")
        before.setdefault(i, []).append((j, category))
        after[j] = after.get(j, 0) + 1
    out = bytearray(b"extern void lr_probe(unsigned);\n")
    for i in range(len(data) + 1):
        out.extend(b"))" * after.get(i, 0))
        for _, category in sorted(before.get(i, ()), reverse=True):
            out.extend(f"(lr_probe({category}),(".encode())
        out.extend(data[i:i+1])
    return bytes(out)


def copy_core(dest):
    plan = validated_plan()
    for rel, spec in plan["files"].items():
        path = dest / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(instrument((CORE / rel).read_bytes(), spec["sites"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", type=Path, help="write a new candidate plan for review")
    opts = cli.parse_args()
    candidate = new_plan()
    if opts.write:
        with opts.write.open("x", encoding="utf-8") as f:
            json.dump(candidate, f, separators=(",", ":"), sort_keys=True)
            f.write("\n")
    elif candidate != validated_plan():
        raise SystemExit("AST plan differs")
    print("AST sites", sum(len(v["sites"]) for v in candidate["files"].values()))
