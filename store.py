"""Persistencia best-effort en Supabase (insight_log, insight_feedback).

Si Supabase no está configurado o falla, el servicio sigue funcionando: la
persistencia nunca debe tumbar una respuesta de insights.
"""
from __future__ import annotations
from typing import Optional
import config
from models import InsightResponse, Periodo, FeedbackRequest

_client = None
_tried = False


def _get_client():
    global _client, _tried
    if _tried:
        return _client
    _tried = True
    if not (config.SUPABASE_URL and config.SUPABASE_SERVICE_ROLE_KEY):
        return None
    try:
        from supabase import create_client
        _client = create_client(config.SUPABASE_URL, config.SUPABASE_SERVICE_ROLE_KEY)
    except Exception:
        _client = None
    return _client


def log_insights(empresa_id: str, periodo: Periodo, response: InsightResponse, grafo_hash: str) -> None:
    client = _get_client()
    if client is None:
        return
    try:
        rows = [{
            "ins_emp_id_empresa": empresa_id,
            "ins_periodo_desde":  periodo.desde,
            "ins_periodo_hasta":  periodo.hasta,
            "ins_grafo_hash":     grafo_hash,
            "ins_tipo":           ins.tipo.value,
            "ins_severidad":      ins.severidad.value,
            "ins_titulo":         ins.titulo,
            "ins_detalle":        ins.detalle,
            "ins_payload":        ins.model_dump(mode="json"),
            "ins_modo":           response.modo,
            "ins_modelo":         response.modelo,
        } for ins in response.insights]
        if rows:
            client.table("insight_log").insert(rows).execute()
    except Exception:
        pass


def log_feedback(fb: FeedbackRequest) -> bool:
    client = _get_client()
    if client is None:
        return False
    try:
        client.table("insight_feedback").insert({
            "inf_ins_id":         fb.insight_id,
            "inf_emp_id_empresa": fb.empresa_id,
            "inf_util":           fb.util,
            "inf_comentario":     fb.comentario,
        }).execute()
        return True
    except Exception:
        return False
