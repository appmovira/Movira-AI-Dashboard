"""movira-ai-insights — FastAPI. Recibe el grafo del dashboard modular y devuelve insights."""
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional

import config
import insights as insights_engine
import store
from models import (
    InsightRequest, InsightResponse, SuggestRequest, FeedbackRequest, ConexionSugerida,
)

app = FastAPI(
    title="Movira AI Insights",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)


async def require_auth(authorization: Optional[str] = Header(default=None)) -> None:
    """Valida el token de servicio. Si INSIGHTS_API_KEY no está seteado → modo dev (sin auth)."""
    if not config.auth_enabled():
        return
    expected = f"Bearer {config.INSIGHTS_API_KEY}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="Token de servicio inválido o ausente")


@app.get("/")
async def root():
    return {
        "service": "movira-ai-insights",
        "status": "ok",
        "modo": "completo" if config.llm_enabled() else "degradado",
        "endpoints": ["/health", "/insights", "/insights/explain", "/connections/suggest", "/summary", "/feedback"],
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "movira-ai-insights",
        "llm": config.llm_enabled(),
        "auth": config.auth_enabled(),
    }


@app.post("/insights", response_model=InsightResponse)
async def post_insights(req: InsightRequest, _=Depends(require_auth)):
    return await insights_engine.generate(req)


@app.post("/insights/explain", response_model=InsightResponse)
async def post_explain(req: InsightRequest, _=Depends(require_auth)):
    # Mismo motor; el dashboard envía solo el sub-grafo aguas arriba del KPI a explicar.
    req.max_insights = min(req.max_insights, 3)
    return await insights_engine.generate(req)


@app.post("/connections/suggest")
async def post_suggest(req: SuggestRequest, _=Depends(require_auth)) -> dict[str, list[ConexionSugerida]]:
    return {"conexiones_sugeridas": insights_engine.suggest_connections(req)}


@app.post("/summary", response_model=InsightResponse)
async def post_summary(req: InsightRequest, _=Depends(require_auth)):
    full = await insights_engine.generate(req)
    full.insights = full.insights[:3]
    return full


@app.post("/feedback")
async def post_feedback(fb: FeedbackRequest, _=Depends(require_auth)):
    ok = store.log_feedback(fb)
    return {"ok": ok}
