"""Evaluador aritmético seguro basado en AST (lista blanca).

Reemplaza el `eval`/`new Function` crudo: solo permite números, las variables
inputN inyectadas, operadores aritméticos y un puñado de funciones. Cualquier
otra cosa (acceso a atributos, nombres no permitidos, llamadas arbitrarias)
levanta ValueError. Ver doc 02 §3.4 y doc 05 §4.
"""
import ast
import operator
from typing import Mapping

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}
_UNARY_OPS = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCS = {
    "min": min,
    "max": max,
    "round": round,
    "abs": abs,
}


def safe_eval(expression: str, variables: Mapping[str, float]) -> float:
    """Evalúa `expression` con las variables dadas. Levanta ValueError/ZeroDivisionError."""
    try:
        tree = ast.parse(expression, mode="eval").body
    except SyntaxError as exc:
        raise ValueError(f"expresión inválida: {exc}") from exc

    def _ev(node: ast.AST) -> float:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("constante no numérica")
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id in variables:
                return float(variables[node.id])
            raise ValueError(f"variable no permitida: {node.id}")
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            return _BIN_OPS[type(node.op)](_ev(node.left), _ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_ev(node.operand))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS
            and not node.keywords
        ):
            return _FUNCS[node.func.id](*[_ev(a) for a in node.args])
        raise ValueError("operación no permitida en la fórmula")

    return float(_ev(tree))


def primary_operator(expression: str) -> str:
    """Devuelve el operador 'raíz' de la expresión: '/', '*', '-', '+', 'groupBy' o '?'."""
    if "groupby" in expression.lower():
        return "groupBy"
    try:
        node = ast.parse(expression, mode="eval").body
    except SyntaxError:
        return "?"
    if isinstance(node, ast.BinOp):
        return {
            ast.Div: "/", ast.FloorDiv: "/", ast.Mult: "*",
            ast.Sub: "-", ast.Add: "+", ast.Mod: "%", ast.Pow: "^",
        }.get(type(node.op), "?")
    return "?"
