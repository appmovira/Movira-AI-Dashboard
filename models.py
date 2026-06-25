"""Modelos Pydantic — contrato público del servicio (ver doc 03)."""
from __future__ import annotations
from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


# ─────────────────────────── Entrada: el grafo y sus valores ───────────────────────────

class NodeFamily(str, Enum):
    source    = "source"      # módulo (Despachos, Finanzas…)
    metric    = "metric"      # agregación
    transform = "transform"   # fórmula / condición  ← aquí vive x+y=z
    output    = "output"      # KPI / visualización
    control   = "control"     # período / filtro


class GraphNode(BaseModel):
    id:     str
    family: NodeFamily
    type:   str
    module: Optional[str] = None
    label:  Optional[str] = None
    config: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id:            str
    source:        str
    target:        str
    source_handle: Optional[str] = None


class NodeValue(BaseModel):
    node_id: str
    kind:    Literal["scalar", "series", "boolean", "dataset_count"] = "scalar"
    value:   Any
    format:  Optional[dict] = None
    previous: Optional[Any] = None
    history:  Optional[list[float]] = None


class Periodo(BaseModel):
    tipo:  Literal["semana", "mes", "trimestre", "rango"] = "mes"
    desde: str
    hasta: str
    anterior_desde: Optional[str] = None
    anterior_hasta: Optional[str] = None


class EmpresaContexto(BaseModel):
    empresa_id: str
    sector:     Optional[str] = None
    ciudad:     Optional[str] = None


class InsightRequest(BaseModel):
    grafo:    list[GraphNode]
    aristas:  list[GraphEdge] = Field(default_factory=list)
    valores:  list[NodeValue] = Field(default_factory=list)
    periodo:  Periodo
    contexto: EmpresaContexto
    max_insights: int = 6
    incluir_conexiones_sugeridas: bool = True


class SuggestRequest(BaseModel):
    modulos_presentes:    list[str]
    modulos_ya_cruzados:  list[list[str]] = Field(default_factory=list)
    contexto:             EmpresaContexto


class FeedbackRequest(BaseModel):
    insight_id: str
    util:       bool
    comentario: Optional[str] = None
    empresa_id: str


# ─────────────────────────── Salida: insights tipados ───────────────────────────

class InsightTipo(str, Enum):
    tendencia     = "tendencia"
    anomalia      = "anomalia"
    correlacion   = "correlacion"
    conexion      = "conexion"
    recomendacion = "recomendacion"
    oportunidad   = "oportunidad"
    riesgo        = "riesgo"
    resumen       = "resumen"


class Severidad(str, Enum):
    info  = "info"
    bajo  = "bajo"
    medio = "medio"
    alto  = "alto"


class AccionSugerida(BaseModel):
    texto:            str
    impacto_estimado: Optional[float] = None
    impacto_unidad:   Optional[str] = None
    supuesto:         Optional[str] = None


class Insight(BaseModel):
    id:            str
    tipo:          InsightTipo
    severidad:     Severidad
    titulo:        str
    detalle:       str
    nodos:         list[str] = Field(default_factory=list)
    aristas:       list[str] = Field(default_factory=list)
    modulos:       list[str] = Field(default_factory=list)
    valor:         Optional[float] = None
    valor_formato: Optional[str] = None
    delta_pct:     Optional[float] = None
    accion:        Optional[AccionSugerida] = None
    confianza:     float = 0.8
    fuente:        Literal["determinista", "llm", "hibrido"] = "hibrido"


class ConexionSugerida(BaseModel):
    modulos:        list[str]
    kpi:            str
    formula:        str
    razon:          str
    valor_estimado: Optional[str] = None


class InsightResponse(BaseModel):
    resumen:              str
    insights:             list[Insight]
    conexiones_sugeridas: list[ConexionSugerida] = Field(default_factory=list)
    generado_en:          str
    modo:                 Literal["completo", "degradado"]
    modelo:               Optional[str] = None
