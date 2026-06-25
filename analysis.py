"""Capa ① — análisis determinista de valores → Finding[] (tendencia, anomalía, riesgo).

Las conexiones (topología, sensibilidad, correlación, sugerencias) viven en
`connections.py`. Aquí va lo que se calcula a partir de los *valores* de los nodos.
"""
from __future__ import annotations
from typing import Optional
import config
import stats
from findings import Finding
from graphctx import GraphContext
from models import NodeValue


def _as_scalar(nv: Optional[NodeValue]) -> Optional[float]:
    if nv is None:
        return None
    v = nv.value
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _as_series(nv: Optional[NodeValue]) -> Optional[list[tuple[str, float]]]:
    if nv is None or not isinstance(nv.value, list):
        return None
    pts: list[tuple[str, float]] = []
    for it in nv.value:
        if isinstance(it, dict) and "value" in it:
            try:
                pts.append((str(it.get("label", "")), float(it["value"])))
            except (TypeError, ValueError):
                continue
    return pts or None


def _fmt_str(fmt: Optional[dict]) -> Optional[str]:
    if not fmt:
        return None
    kind = fmt.get("kind")
    if kind == "currency":
        return f"currency:{fmt.get('currency', 'COP')}"
    if kind == "percent":
        return "percent"
    if kind == "duration":
        return f"duration:{fmt.get('unit', 'min')}"
    if kind == "number":
        return "number"
    return None


def _fmt_human(value: float, fmt_str: Optional[str]) -> str:
    if fmt_str and fmt_str.startswith("currency"):
        return f"${value:,.0f}".replace(",", ".")
    if fmt_str == "percent":
        return f"{value:.0f}%"
    if fmt_str and fmt_str.startswith("duration"):
        return f"{value:.0f} min"
    return f"{value:,.0f}".replace(",", ".")


def _severity_for_trend(delta_pct: float, down_is_good: Optional[bool]) -> str:
    a = abs(delta_pct)
    if a >= 25:
        base = "alto"
    elif a >= 10:
        base = "medio"
    elif a >= config.UMBRAL_TENDENCIA_PCT:
        base = "bajo"
    else:
        base = "info"
    # Si es una métrica "mejor cuando baja" (costo) y subió → un escalón más arriba
    if down_is_good and delta_pct > 0 and base in ("bajo", "medio"):
        base = {"bajo": "medio", "medio": "alto"}[base]
    return base


def _trend_direction_hint(node) -> Optional[bool]:
    """True si el KPI es 'mejor cuando baja' (down_good)."""
    if not node:
        return None
    trend = node.config.get("trend") or {}
    direction = trend.get("direction")
    if direction == "down_good":
        return True
    if direction == "up_good":
        return False
    return None


def collect(ctx: GraphContext) -> list[Finding]:
    findings: list[Finding] = []
    fid = 0

    def next_id() -> str:
        nonlocal fid
        fid += 1
        return f"f{fid}"

    # ── Tendencia: KPIs (nodos output) con valor anterior ──
    for node in ctx.req.grafo:
        if node.family.value != "output":
            continue
        nv = ctx.value(node.id)
        cur = _as_scalar(nv)
        prev = _as_scalar(NodeValue(node_id=node.id, value=nv.previous)) if (nv and nv.previous is not None) else None
        if cur is None or prev is None:
            continue
        delta = stats.pct_change(cur, prev)
        if delta is None or abs(delta) < config.UMBRAL_TENDENCIA_PCT:
            continue
        down_good = _trend_direction_hint(node)
        fmt = _fmt_str(nv.format)
        label = ctx.label(node.id)
        direccion = "subió" if delta > 0 else "bajó"
        findings.append(Finding(
            id=next_id(),
            tipo="tendencia",
            severidad=_severity_for_trend(delta, down_good),
            titulo=f"{label} {direccion} {abs(delta):.0f}%",
            detalle=f"Pasó de {_fmt_human(prev, fmt)} a {_fmt_human(cur, fmt)} respecto al período anterior.",
            nodos=[node.id],
            modulos=_modules_for(ctx, node.id),
            valor=cur,
            valor_formato=fmt,
            delta_pct=delta,
            confianza=1.0,
            datos={"anterior": prev, "actual": cur},
        ))

    # ── Anomalía: valores con historia (z-score) o series con un punto atípico ──
    for nv in ctx.req.valores:
        node = ctx.node(nv.node_id)
        if node is None:
            continue
        cur = _as_scalar(nv)
        if cur is not None and nv.history:
            z = stats.zscore(cur, nv.history)
            if z is not None and abs(z) >= config.UMBRAL_ANOMALIA_Z:
                fmt = _fmt_str(nv.format)
                findings.append(Finding(
                    id=next_id(),
                    tipo="anomalia",
                    severidad="medio",
                    titulo=f"{ctx.label(nv.node_id)} fuera de lo normal",
                    detalle=f"El valor actual ({_fmt_human(cur, fmt)}) se desvía {abs(z):.1f}σ de su comportamiento usual.",
                    nodos=[nv.node_id],
                    modulos=_modules_for(ctx, nv.node_id),
                    valor=cur,
                    valor_formato=fmt,
                    confianza=0.8,
                ))
            continue
        # Serie intra-período: detectar el punto más atípico
        series = _as_series(nv)
        if series and len(series) >= 4:
            vals = [v for _, v in series]
            idx = _outlier_index(vals)
            if idx is not None:
                label, val = series[idx]
                fmt = _fmt_str(nv.format)
                findings.append(Finding(
                    id=next_id(),
                    tipo="anomalia",
                    severidad="medio",
                    titulo=f"{label} se sale del patrón en {ctx.label(nv.node_id)}",
                    detalle=f"{label} marcó {_fmt_human(val, fmt)}, muy por encima/debajo del resto del período.",
                    nodos=[nv.node_id],
                    modulos=_modules_for(ctx, nv.node_id),
                    valor=val,
                    valor_formato=fmt,
                    confianza=0.75,
                    datos={"punto": label},
                ))

    findings.extend(_domain_rules(ctx, next_id))
    return findings


def _outlier_index(vals: list[float]) -> Optional[int]:
    if len(vals) < 4:
        return None
    sd = stats.pstdev(vals)
    if sd == 0:
        return None
    m = stats.mean(vals)
    idx = max(range(len(vals)), key=lambda i: abs(vals[i] - m))
    return idx if abs(vals[idx] - m) / sd >= config.UMBRAL_ANOMALIA_Z else None


def _modules_for(ctx: GraphContext, node_id: str) -> list[str]:
    n = ctx.node(node_id)
    if n and n.module:
        return [n.module]
    mod = ctx.upstream_module(node_id)
    return [mod] if mod else []


def _domain_rules(ctx: GraphContext, next_id) -> list[Finding]:
    """Reglas de negocio Movira (extensible). Conservadoras para no dar falsos positivos."""
    out: list[Finding] = []
    for nv in ctx.req.valores:
        node = ctx.node(nv.node_id)
        if node is None:
            continue
        label = (ctx.label(nv.node_id) or "").lower()
        cur = _as_scalar(nv)
        fmt = _fmt_str(nv.format)
        # Riesgo: pagos vencidos / por vencer con monto > 0
        if cur and cur > 0 and ("vencid" in label or "por vencer" in label) and (fmt or "").startswith("currency"):
            out.append(Finding(
                id=next_id(),
                tipo="riesgo",
                severidad="alto",
                titulo=f"Tienes pagos en riesgo: {_fmt_human(cur, fmt)}",
                detalle="Hay pagos pendientes que vencen pronto. Revísalos para no bloquear nuevas órdenes.",
                nodos=[nv.node_id],
                modulos=_modules_for(ctx, nv.node_id),
                valor=cur,
                valor_formato=fmt,
                confianza=0.9,
            ))
    return out
