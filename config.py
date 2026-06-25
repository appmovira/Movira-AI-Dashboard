"""Configuración centralizada — lee variables de entorno con defaults seguros."""
import os
from dotenv import load_dotenv

load_dotenv()


def _float(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, default))
    except (TypeError, ValueError):
        return default


def _int(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, default))
    except (TypeError, ValueError):
        return default


# LLM (Groq)
GROQ_API_KEY   = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL     = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_API_URL   = "https://api.groq.com/openai/v1/chat/completions"
LLM_TIMEOUT_S  = _float("LLM_TIMEOUT_S", 8.0)
LLM_TEMPERATURE = _float("LLM_TEMPERATURE", 0.2)
LLM_MAX_TOKENS = _int("LLM_MAX_TOKENS", 1200)

# Auth servicio-a-servicio
INSIGHTS_API_KEY = os.environ.get("INSIGHTS_API_KEY", "")

# Supabase (persistencia best-effort)
SUPABASE_URL              = os.environ.get("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

# Umbrales de la capa determinista (ver doc 04 §6)
UMBRAL_TENDENCIA_PCT   = _float("UMBRAL_TENDENCIA_PCT", 5.0)
UMBRAL_ANOMALIA_Z      = _float("UMBRAL_ANOMALIA_Z", 2.5)
UMBRAL_CORRELACION_R   = _float("UMBRAL_CORRELACION_R", 0.6)
MAX_INSIGHTS           = _int("MAX_INSIGHTS", 6)
CACHE_TTL_S            = _int("CACHE_TTL_S", 300)

# Dominios permitidos (CORS)
CORS_ORIGINS = [
    "https://empresas.movira.com.co",
    "https://admin.movira.com.co",
    "https://app.movira.com.co",
    "http://localhost:3000",
]


def llm_enabled() -> bool:
    return bool(GROQ_API_KEY)


def auth_enabled() -> bool:
    return bool(INSIGHTS_API_KEY)
