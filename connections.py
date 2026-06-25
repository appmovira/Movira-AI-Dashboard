"""Capa ① — inteligencia de CONEXIONES (ver doc 05).

Por cada fórmula que cruza módulos: la explica, calcula su punto de apalancamiento
(sensibilidad) y, si los datos lo permiten, la correlación entre sus entradas.
También sugiere conexiones valiosas que la empresa aún no ha hecho.
"""
from __future__ import annotations
import ast
from typing import Optional
import config
import stats
from findings import Finding
from formula import safe_eval, primary_operator
from graphctx import GraphContext
from models import ConexionSugerida


# Operadores NO conmutativos (÷, −): el orden de los operandos cambia el significado.
# Se llavea por (operador, tupla ordenada numerador→denominador).
PATRONES_ORD: dict[tuple[str, tuple[str, ...]], tuple[str, str]] = {
    ("/", ("finanzas", "despachos")): (
        "Costo por entrega",
        "Divide tu gasto entre las entregas: cuánto te cuesta mover cada despacho. Es tu eficiencia operativa.",
    ),
    ("/", ("despachos", "finanzas")): (
        "Productividad del gasto",
        "Cuántas entregas obtienes por cada peso invertido en transporte.",
    ),
    ("/", ("finanzas", "tiempos")): (
        "Costo por hora de operación",
        "Relaciona tu gasto con el tiempo de operación.",
    ),
    ("/", ("despachos", "tiempos")): (
        "Velocidad de operación",
        "Qué tan rápido completas tus despachos.",
    ),
}

# Operadores conmutativos (×, +, groupBy): el orden no importa → se llavea por frozenset.
PATRONES_SET: dict[tuple[str, frozenset], tuple[str, str]] = {
    ("*", frozenset({"tiempos", "calidad"})): (
        "Servicio integral",
        "Combina puntualidad con calificación: te dice si entregas rápido Y bien al mismo tiempo.",
    ),
    ("groupBy", frozenset({"finanzas", "geografia"})): (
        "Concentración de gasto",
        "Dónde se va tu plata: el gasto repartido por ciudad/zona.",
    ),
}

# Librería de conexiones de alto valor (semilla del catálogo de KPIs del dashboard modular).
LIBRERIA: list[ConexionSugerida] = [
    ConexionSugerida(modulos=["despachos", "finanzas"], kpi="Costo por entrega", formula="input2 / input1",
                     razon="Es tu indicador de eficiencia: cuánto te cuesta mover cada despacho."),
    ConexionSugerida(modulos=["finanzas", "despachos"], kpi="Costo por km", formula="input1 / input2",
                     razon="Revela qué tan caro es tu transporte por distancia recorrida."),
    ConexionSugerida(modulos=["tiempos", "calidad"], kpi="Entregas puntuales y bien calificadas", formula="input1 * input2",
                     razon="Cruza puntualidad con calificación: muestra si tu rapidez no sacrifica calidad."),
    ConexionSugerida(modulos=["finanzas", "geografia"], kpi="Gasto por ciudad", formula="groupBy(ciudad)",
                     razon="Te muestra en qué zonas se concentra tu gasto logístico."),
    ConexionSugerida(modulos=["despachos", "tiempos"], kpi="Velocidad de operación", formula="input2 / input1",
                     razon="Indica qué tan rápido cierras el ciclo de cada despacho."),
    ConexionSugerida(modulos=["despachos", "calidad"], kpi="Calidad por volumen", formula="input2 / input1",
                     razon="Si creces en volumen sin perder calificación, vas bien."),
]


def _scalar_input(ctx: GraphContext, node_id: str) -> Optional[float]:
    nv = ctx.value(node_id)
    if nv is None or isinstance(nv.value, bool):
        return None
    return float(nv.value) if isinstance(nv.value, (int, float)) else None


def collect(ctx: GraphContext) -> list[Finding]:
    findings: list[Finding] = []
    fid = 0

    def next_id() -> str:
        nonlocal fid
        fid += 1
        return f"c{fid}"

    for tnode in ctx.transform_nodes():
        expression = str(tnode.config.get("expression", ""))
        in_edges = ctx.ordered_inputs(tnode.id)
        if not in_edges:
            continue

        # input1, input2, … en el orden recibido (= orden del dashboard)
        input_modules: list[Optional[str]] = []
        input_values: dict[str, float] = {}
        input_node_ids: list[str] = []
        for i, e in enumerate(in_edges, start=1):
            input_node_ids.append(e.source)
            input_modules.append(ctx.upstream_module(e.source))
            val = _scalar_input(ctx, e.source)
            if val is not None:
                input_values[f"input{i}"] = val

        mods = [m for m in input_modules if m]
        ordered_mods = _operand_modules(expression, input_modules)
        kpi_node = ctx.downstream_output(tnode.id)
        op = primary_operator(expression)
        edge_ids = [e.id for e in in_edges] + ([out.id for out in ctx.out_edges.get(tnode.id, [])])
        nodos = [tnode.id] + ([kpi_node.id] if kpi_node else [])

        # ── 1. Explicar la conexión ──
        titulo, detalle = _describir(op, ordered_mods, mods, kpi_node)
        findings.append(Finding(
            id=next_id(),
            tipo="conexion",
            severidad="info",
            titulo=titulo,
            detalle=detalle,
            nodos=nodos,
            aristas=edge_ids,
            modulos=sorted(set(mods)),
            confianza=1.0,
            datos={"operador": op, "expresion": expression},
        ))

        # ── 2. Punto de apalancamiento (sensibilidad) ──
        if len(input_values) >= 2:
            lev = _sensitivity(expression, input_values, input_modules)
            if lev is not None:
                dominante_mod, factor = lev
                findings.append(Finding(
                    id=next_id(),
                    tipo="recomendacion",
                    severidad="bajo",
                    titulo=f"Tu palanca está en {dominante_mod or 'una de las entradas'}",
                    detalle=(f"Para mover este indicador, ajustar «{dominante_mod}» pesa "
                             f"~{factor:.1f}× más que la otra entrada. Enfócate ahí primero."),
                    nodos=nodos,
                    aristas=edge_ids,
                    modulos=sorted(set(mods)),
                    confianza=0.85,
                    datos={"factor_apalancamiento": round(factor, 2)},
                ))

        # ── 3. Correlación entre entradas conectadas ──
        if len(input_node_ids) >= 2:
            a, b = input_node_ids[0], input_node_ids[1]
            hist_a = (ctx.value(a).history if ctx.value(a) else None)
            hist_b = (ctx.value(b).history if ctx.value(b) else None)
            if hist_a and hist_b:
                r = stats.pearson(hist_a, hist_b)
                if r is not None and abs(r) >= config.UMBRAL_CORRELACION_R:
                    rel = "suben juntas" if r > 0 else "se mueven en sentido contrario"
                    findings.append(Finding(
                        id=next_id(),
                        tipo="correlacion",
                        severidad="info",
                        titulo=f"{ctx.label(a)} y {ctx.label(b)} {rel}",
                        detalle=(f"Parece que cuando una cambia, la otra también (correlación {r:+.2f}). "
                                 "Es una observación, no una causa probada."),
                        nodos=[a, b],
                        aristas=edge_ids,
                        modulos=sorted(set(mods)),
                        confianza=min(0.9, abs(r)),
                        datos={"r": round(r, 2)},
                    ))

    return findings


def _operand_modules(expression: str, input_modules: list[Optional[str]]) -> list[Optional[str]]:
    """Módulos en el orden en que sus inputs aparecen en la expresión (izq→der)."""
    try:
        tree = ast.parse(expression, mode="eval").body
    except SyntaxError:
        return [m for m in input_modules if m]
    order: list[str] = []

    def walk(n: ast.AST) -> None:
        if isinstance(n, ast.BinOp):
            walk(n.left); walk(n.right)
        elif isinstance(n, ast.UnaryOp):
            walk(n.operand)
        elif isinstance(n, ast.Call):
            for a in n.args:
                walk(a)
        elif isinstance(n, ast.Name):
            order.append(n.id)

    walk(tree)
    mods: list[Optional[str]] = []
    for name in order:
        if name.startswith("input"):
            try:
                idx = int(name[5:]) - 1
            except ValueError:
                continue
            if 0 <= idx < len(input_modules):
                mods.append(input_modules[idx])
    return mods or [m for m in input_modules if m]


def _describir(op: str, ordered_mods: list[Optional[str]], mods: list[str], kpi_node) -> tuple[str, str]:
    clean_ordered = tuple(m for m in ordered_mods if m)
    nombre_sentido = None
    if op in ("/", "-"):
        nombre_sentido = PATRONES_ORD.get((op, clean_ordered))
    if nombre_sentido is None:
        nombre_sentido = PATRONES_SET.get((op, frozenset(m for m in mods if m)))

    if nombre_sentido:
        nombre, sentido = nombre_sentido
        cruce = " × ".join(_titlecase(m) for m in sorted(set(mods)))
        return f"{cruce} = {nombre}", sentido

    # Fallback genérico legible
    cruce = " y ".join(_titlecase(m) for m in sorted(set(mods))) or "estos módulos"
    kpi_label = (kpi_node.label if kpi_node else None) or "un indicador"
    op_txt = {"/": "relaciona", "*": "combina", "-": "compara", "+": "suma", "groupBy": "reparte"}.get(op, "cruza")
    return (f"Conexión: {cruce}", f"Esta conexión {op_txt} {cruce} para producir «{kpi_label}».")


def _sensitivity(expression: str, inputs: dict[str, float], input_modules: list[Optional[str]]) -> Optional[tuple[Optional[str], float]]:
    """Estima qué entrada mueve más al resultado (elasticidad). Devuelve (módulo_dominante, factor)."""
    try:
        base = safe_eval(expression, inputs)
    except (ValueError, ZeroDivisionError):
        return None
    if base == 0:
        return None
    elasticities: list[tuple[str, float]] = []
    for key, val in inputs.items():
        if val == 0:
            continue
        bumped = dict(inputs)
        bumped[key] = val * 1.01
        try:
            new = safe_eval(expression, bumped)
        except (ValueError, ZeroDivisionError):
            continue
        # elasticidad ≈ (%Δresultado) / (%Δentrada=1%)
        elasticities.append((key, abs((new - base) / base) / 0.01))
    if len(elasticities) < 2:
        return None
    elasticities.sort(key=lambda t: t[1], reverse=True)
    (top_key, top_e), (_, second_e) = elasticities[0], elasticities[1]
    if second_e == 0:
        factor = top_e if top_e > 1 else 2.0
    else:
        factor = top_e / second_e
    idx = int(top_key.replace("input", "")) - 1
    dominante_mod = input_modules[idx] if 0 <= idx < len(input_modules) else None
    if factor < 1.2:   # entradas con peso parecido → no vale la pena el insight
        return None
    return (_titlecase(dominante_mod) if dominante_mod else None, factor)


def suggest(present_modules: list[str], already_crossed: list[list[str]], sector: Optional[str] = None) -> list[ConexionSugerida]:
    present = set(present_modules)
    crossed = {frozenset(pair) for pair in already_crossed}
    out: list[ConexionSugerida] = []
    for conn in LIBRERIA:
        needed = set(conn.modulos)
        if not needed.issubset(present):
            continue
        if frozenset(conn.modulos) in crossed:
            continue
        if any(frozenset(conn.modulos) == frozenset(c.modulos) for c in out):
            continue
        out.append(conn)
    return out


def _titlecase(mod: Optional[str]) -> str:
    return (mod or "").capitalize()
