# Movira AI — Motor de Insights (Copiloto Logístico)

Backend de IA que recibe el **grafo del dashboard modular** de una empresa (módulos + conexiones +
valores ya calculados) y devuelve **insights en lenguaje natural**: qué significan las conexiones,
qué valor generan, qué cambió, qué hacer y qué conexiones faltan.

Es el gemelo de `movira-ai-backend` (precios), pero para **interpretar** tableros en vez de cotizar.

---

## Cómo funciona

Pipeline de 3 capas (ver `docs/movira-ai-insights/` para el detalle):

1. **① Determinista (Python):** analiza la topología del grafo y la estadística de los valores →
   *hechos* (tendencias, anomalías, correlaciones, explicación de conexiones, apalancamiento).
2. **② LLM (Groq, 1 llamada):** redacta, prioriza y recomienda sobre esos hechos. **Nunca inventa
   cifras.** Si falla, el servicio degrada a solo ①.
3. **③ Ensamblado:** une número + narrativa, ordena por impacto, recorta a top-N, persiste.

> **El número siempre nace en ①; la IA solo lo explica.** Esto hace los insights auditables.

---

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET`  | `/health` | Estado del servicio (incluye si LLM/auth están activos) |
| `POST` | `/insights` | Grafo + valores → insights del tablero completo |
| `POST` | `/insights/explain` | Explica un KPI puntual (sub-grafo) |
| `POST` | `/connections/suggest` | Sugiere conexiones valiosas no usadas |
| `POST` | `/summary` | Resumen + top-3 (para email/encabezado) |
| `POST` | `/feedback` | La empresa marca un insight como útil/no útil |

Contratos completos: `docs/movira-ai-insights/03-contratos-api.md`.

---

## Correr local

```bash
pip install -r requirements.txt
cp .env.example .env          # opcional: GROQ_API_KEY para modo completo
uvicorn main:app --reload     # http://localhost:8000
```

Sin `GROQ_API_KEY` el servicio corre en **modo degradado** (insights deterministas, sin IA).

### Probar
```bash
curl -X POST http://localhost:8000/insights \
  -H "Content-Type: application/json" \
  -d @examples/insight_request.json
```

---

## Variables de entorno

| Variable | Descripción |
|----------|-------------|
| `GROQ_API_KEY` | Clave de Groq. Sin ella → modo degradado |
| `GROQ_MODEL` | Default `llama-3.3-70b-versatile` |
| `INSIGHTS_API_KEY` | Token que el dashboard envía (`Bearer`). Vacío → sin auth (solo dev) |
| `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` | Persistencia best-effort de `insight_log` |

---

## Deploy

Automático en **Render** al hacer push (ver `render.yaml`). Python 3.12, `uvicorn`, health `/health`.
Antes de usar persistencia: ejecutar `migrations/001_insight_log.sql` en Supabase.

---

## Estructura

```
movira-ai-insights/
├── main.py          # FastAPI — rutas, CORS, auth, health
├── models.py        # Pydantic — contrato público (request/response)
├── config.py        # Variables de entorno + umbrales
├── analysis.py      # ① determinista: tendencias, anomalías, reglas de dominio
├── connections.py   # ① inteligencia de CONEXIONES: explicar, apalancar, correlacionar, sugerir
├── graphctx.py      # índice navegable del grafo entrante
├── stats.py         # estadística en Python puro (sin numpy)
├── formula.py       # evaluador aritmético seguro (AST, lista blanca)
├── findings.py      # `Finding`: el hecho determinista interno
├── llm.py           # ② Groq (1 llamada, json_object, degradación elegante)
├── prompts.py       # system/user prompts + few-shot
├── insights.py      # ③ orquestación: une ①+②, ordena, cachea, persiste
├── store.py         # Supabase best-effort (insight_log, insight_feedback)
├── migrations/      # SQL para Supabase
├── examples/        # payloads de ejemplo
└── render.yaml      # deploy Render
```
