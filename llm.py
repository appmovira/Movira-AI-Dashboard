"""Capa ② — narrativa con Groq (una sola llamada). Espejo de movira-ai-backend/llm.py.

Devuelve None ante cualquier fallo → el orquestador cae a modo degradado.
"""
from __future__ import annotations
import json
from typing import Optional
import httpx
import config
import prompts
from findings import Finding
from models import Periodo, EmpresaContexto


async def narrar(
    findings: list[Finding],
    periodo: Periodo,
    contexto: EmpresaContexto,
    max_insights: int,
) -> Optional[dict]:
    """Una llamada a Groq con todos los hechos. Returns {resumen, insights[]} o None."""
    if not config.llm_enabled() or not findings:
        return None

    user_prompt = prompts.build_user_prompt(findings, periodo, contexto, max_insights)

    try:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT_S) as client:
            r = await client.post(
                config.GROQ_API_URL,
                headers={
                    "Authorization": f"Bearer {config.GROQ_API_KEY}",
                    "Content-Type":  "application/json",
                },
                json={
                    "model":    config.GROQ_MODEL,
                    "messages": [
                        {"role": "system", "content": prompts.SYSTEM_PROMPT},
                        {"role": "user",   "content": user_prompt},
                    ],
                    "temperature":     config.LLM_TEMPERATURE,
                    "max_tokens":      config.LLM_MAX_TOKENS,
                    "response_format": {"type": "json_object"},
                },
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            data = json.loads(content)

        if not isinstance(data, dict) or "insights" not in data:
            return None
        return data

    except Exception:
        return None
