from __future__ import annotations

import ast

from lce.models.context_models import SymbolInfo


def format_python_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = [arg.arg for arg in node.args.args]
    return f"{node.name}({', '.join(args)})"


def symbols_from_python_tree(tree: ast.AST) -> list[SymbolInfo]:
    symbols: list[SymbolInfo] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="class",
                    line=node.lineno,
                    signature=node.name,
                )
            )
        elif isinstance(node, ast.FunctionDef):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="function",
                    line=node.lineno,
                    signature=format_python_signature(node),
                )
            )
        elif isinstance(node, ast.AsyncFunctionDef):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="async_function",
                    line=node.lineno,
                    signature=format_python_signature(node),
                )
            )
    return sorted(symbols, key=lambda symbol: (symbol.line, symbol.name))
