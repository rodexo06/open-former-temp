"""Static tests for app.py wiring that must not execute Streamlit runtime code."""
from __future__ import annotations

import ast
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _parse_app() -> ast.Module:
    return ast.parse(APP_PATH.read_text(encoding="utf-8"))


def _has_render_batch_tab_import(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == "normer.ui.batch_view"
        and any(alias.name == "render_batch_tab" for alias in node.names)
        for node in tree.body
    )


def _is_csv_tabs_assignment(node: ast.AST) -> bool:
    if not isinstance(node, ast.Assign):
        return False
    if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Tuple):
        return False

    target_names = [target.id for target in node.targets[0].elts if isinstance(target, ast.Name)]
    if target_names != ["chat_tab", "batch_tab"]:
        return False

    call = node.value
    if not isinstance(call, ast.Call):
        return False
    if not isinstance(call.func, ast.Attribute):
        return False
    if not isinstance(call.func.value, ast.Name) or call.func.value.id != "st":
        return False
    if call.func.attr != "tabs" or len(call.args) != 1:
        return False

    labels = call.args[0]
    if not isinstance(labels, ast.List):
        return False

    return [label.value for label in labels.elts if isinstance(label, ast.Constant)] == [
        "Análise Individual",
        "Lote (CSV)",
    ]


def _is_render_batch_tab_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    if not isinstance(node.func, ast.Name) or node.func.id != "render_batch_tab":
        return False
    return [arg.id for arg in node.args if isinstance(arg, ast.Name)] == [
        "vectorstore",
        "api_key",
        "search_depth",
    ]


def _has_render_batch_tab_call_inside_batch_tab(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.With):
            continue
        context_names = [
            item.context_expr.id
            for item in node.items
            if isinstance(item.context_expr, ast.Name)
        ]
        if "batch_tab" not in context_names:
            continue
        if any(_is_render_batch_tab_call(child) for child in ast.walk(node)):
            return True
    return False


def test_should_wire_batch_csv_tab_in_app_without_importing_runtime():
    """Protects CSV tab wiring without importing app.py or running Streamlit code."""
    tree = _parse_app()

    assert _has_render_batch_tab_import(tree)
    assert any(_is_csv_tabs_assignment(node) for node in tree.body)
    assert _has_render_batch_tab_call_inside_batch_tab(tree)