"""Capa ③ — orquestación: une ① (determinista) + ② (LLM), valida, ordena y persiste."""
from __future__ import annotations
import asyncio
import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Optional

import analysis
import config
import connections
import llm
import store
from findings import Finding
from graphctx import GraphContext
from models import (
    AccionSugerida, ConexionSugerida, EmpresaContexto, Insight, InsightRequest,
    InsightResponse, InsightTipo, Periodo, Severidad, SuggestRequest,
)

_SEV_RANK = {"alto": 3, "medio": 2, "bajo": 1, "info": 0}

# Caché en memoria por hash del request (TTL corto)
_cache: dict[str, tuple[float, InsightResponse]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _graph_hash(req: InsightRequest) -> str:
    payload = {
        "g": [n.model_dump(mode="json") for n in req.grafo],
        "e": [e.model_dump(mode="json") for e in req.aristas],
        "v": [v.model_dump(mode="json") for v in req.valores],
        "p": req.periodo.model_dump(mode="json"),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _num(x) -> Optional[float]:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    return None


def _to_insight(finding: Finding, llm_item: Optional[dict]) -> Insight:
    titulo, detalle, fuente = finding.titulo, finding.detalle, "determinista"
    accion: Optional[AccionSugerida] = None

    if llm_item:
        titulo = llm_item.get("titulo") or titulo
        detalle = llm_item.get("detalle") or detalle
        fuente = "hibrido"
        a = llm_item.get("accion")
        if isinstance(a, dict) and a.get("texto"):
            # Las cifras CLAVE (valor/delta) se bloquean desde el finding; el impacto de la
            # acción es una estimación del LLM, claramente etiquetada como tal.
            accion = AccionSugerida(
                texto=str(a["texto"]),
                impacto_estimado=_num(a.get("impacto_estimado")),
                impacto_unidad=a.get("impacto_unidad"),
                supuesto=a.get("supuesto"),
            )

    if accion is None and finding.accion_texto:
        accion = AccionSugerida(
            texto=finding.accion_texto,
            impacto_estimado=finding.accion_impacto,
            impacto_unidad=finding.accion_unidad,
            supuesto=finding.accion_supuesto,
        )

    return Insight(
        id=finding.id,
        tipo=InsightTipo(finding.tipo),
        severidad=Severidad(finding.severidad),
        titulo=titulo,
        detalle=detalle,
        nodos=finding.nodos,
        aristas=finding.aristas,
        modulos=finding.modulos,
        valor=finding.valor,                              # ← cifra bloqueada (determinista)
        valor_formato=finding.valor_formato,
        delta_pct=round(finding.delta_pct, 1) if finding.delta_pct is not None else None,
        accion=accion,
        confianza=finding.confianza,
        fuente=fuente,
    )


def _sort_key(ins: Insight):
    return (
        _SEV_RANK.get(ins.severidad.value, 0),
        abs(ins.delta_pct or 0),
        ins.confianza,
    )


def _fallback_resumen(findings: list[Finding]) -> str:
    if not findings:
        return "No hay suficientes datos en el período para generar observaciones."
    top = max(findings, key=lambda f: (_SEV_RANK.get(f.severidad, 0), abs(f.delta_pct or 0)))
    return top.titulo + "."


def _oportunidad_finding(conn: ConexionSugerida, fid: str) -> Finding:
    cruce = " × ".join(m.capitalize() for m in conn.modulos)
    return Finding(
        id=fid,
        tipo="oportunidad",
        severidad="bajo",
        titulo=f"Conexión sin usar: {cruce}",
        detalle=f"Cruzar {cruce} te daría «{conn.kpi}». {conn.razon}",
        modulos=conn.modulos,
        confianza=0.7,
        datos={"kpi_sugerido": conn.kpi},
    )


def _ensure_one_connection(ordered: list[Insight], all_insights: list[Insight], limit: int) -> list[Insight]:
    """Garantiza que al menos un insight de tipo 'conexion' quede visible (valor del producto)."""
    result = ordered[:limit]
    if any(i.tipo == InsightTipo.conexion for i in result):
        return result
    conexion = next((i for i in all_insights if i.tipo == InsightTipo.conexion), None)
    if conexion and result:
        result[-1] = conexion
    elif conexion:
        result.append(conexion)
    return result


async def generate(req: InsightRequest) -> InsightResponse:
    h = _graph_hash(req)
    cached = _cache.get(h)
    if cached and (time.time() - cached[0]) < config.CACHE_TTL_S:
        return cached[1]

    ctx = GraphContext(req)
    findings: list[Finding] = analysis.collect(ctx) + connections.collect(ctx)

    crossed = [f.modulos for f in findings if f.tipo == "conexion" and len(f.modulos) >= 2]
    suggested: list[ConexionSugerida] = (
        connections.suggest(ctx.present_modules(), crossed, req.contexto.sector)
        if req.incluir_conexiones_sugeridas else []
    )
    # Sembrar 1 oportunidad como finding para que la IA la narre (sin duplicar el canal estructurado)
    if suggested:
        findings.append(_oportunidad_finding(suggested[0], f"o{len(findings) + 1}"))

    narrative = await llm.narrar(findings, req.periodo, req.contexto, req.max_insights)
    by_id = {f.id: f for f in findings}

    if narrative:
        modo, modelo = "completo", config.GROQ_MODEL
        insights: list[Insight] = []
        used: set[str] = set()
        for item in narrative.get("insights", []):
            f = by_id.get(item.get("finding_id"))
            if f and f.id not in used:
                insights.append(_to_insight(f, item))
                used.add(f.id)
        # Hechos de alta severidad que el LLM haya omitido se incluyen igual
        for f in findings:
            if f.id not in used and f.severidad == "alto":
                insights.append(_to_insight(f, None))
        resumen = narrative.get("resumen") or _fallback_resumen(findings)
    else:
        modo, modelo = "degradado", None
        insights = [_to_insight(f, None) for f in findings]
        resumen = _fallback_resumen(findings)

    all_insights = list(insights)
    insights.sort(key=_sort_key, reverse=True)
    insights = _ensure_one_connection(insights, all_insights, req.max_insights)

    response = InsightResponse(
        resumen=resumen,
        insights=insights,
        conexiones_sugeridas=suggested,
        generado_en=_now_iso(),
        modo=modo,
        modelo=modelo,
    )

    _cache[h] = (time.time(), response)
    try:
        await asyncio.to_thread(store.log_insights, req.contexto.empresa_id, req.periodo, response, h)
    except Exception:
        pass

    return response


def suggest_connections(req: SuggestRequest) -> list[ConexionSugerida]:
    return connections.suggest(req.modulos_presentes, req.modulos_ya_cruzados, req.contexto.sector)
