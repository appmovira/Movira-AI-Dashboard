"""`Finding`: el hecho determinista interno (capa ①).

Un Finding es un hecho numérico cierto extraído del grafo+valores. La capa LLM
solo lo redacta; nunca cambia sus cifras. De aquí salen los Insight finales.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Finding:
    id:            str
    tipo:          str                 # InsightTipo.value
    severidad:     str                 # Severidad.value (calculada determinista)
    titulo:        str                 # texto de plantilla (fallback y contexto al LLM)
    detalle:       str                 # texto de plantilla
    nodos:         list[str] = field(default_factory=list)
    aristas:       list[str] = field(default_factory=list)
    modulos:       list[str] = field(default_factory=list)
    valor:         Optional[float] = None
    valor_formato: Optional[str] = None
    delta_pct:     Optional[float] = None
    confianza:     float = 1.0
    # acción sugerida (cuando la capa ① ya puede proponerla por reglas de dominio)
    accion_texto:    Optional[str] = None
    accion_impacto:  Optional[float] = None
    accion_unidad:   Optional[str] = None
    accion_supuesto: Optional[str] = None
    # contexto extra para el prompt del LLM (no se devuelve al cliente)
    datos: dict = field(default_factory=dict)

    def llm_context(self) -> dict:
        """Versión compacta que se envía al LLM (hechos, sin ruido)."""
        d = {
            "id": self.id,
            "tipo": self.tipo,
            "titulo": self.titulo,
            "detalle": self.detalle,
            "modulos": self.modulos,
        }
        if self.valor is not None:
            d["valor"] = self.valor
            d["valor_formato"] = self.valor_formato
        if self.delta_pct is not None:
            d["delta_pct"] = round(self.delta_pct, 1)
        if self.datos:
            d["datos"] = self.datos
        return d
