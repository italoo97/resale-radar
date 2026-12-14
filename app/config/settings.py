"""Configurações lidas de variáveis de ambiente (.env)."""
import os
from pathlib import Path


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _i(name: str, default: int) -> int:
    return int(os.getenv(name, default))


BASE_DIR = Path(__file__).resolve().parents[2]  # repo root

# Carrega o .env quando roda fora do Docker (no compose o env_file já faz isso).
# Variáveis já definidas no ambiente têm prioridade.
_env = BASE_DIR / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8").splitlines():
        _k, _sep, _v = _line.partition("=")
        if _sep and not _k.strip().startswith("#"):
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
# Cache local do runner (sempre SQLite).
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "data" / "ofertas.db"))
# Canônico remoto (Supabase). Vazio = sync desligado. Secrets só no .env.
DATABASE_URL = os.getenv("DATABASE_URL", "")
SITES_FILE = os.getenv("SITES_FILE", str(BASE_DIR / "config" / "sites.yaml"))

# Agendamento
# Fila de verificação: o Cron chama a cada 5 min e cada chamada processa um lote.
CHECK_INTERVAL_MIN = _i("CHECK_INTERVAL_MIN", 60)   # cada variação é checada a cada N min
CHECK_BATCH_SIZE = _i("CHECK_BATCH_SIZE", 25)       # variações por lote (~4 min de navegador)
# Tempo máximo de um lote; passou disso, o processo do ciclo (e o Chromium) é morto.
CYCLE_TIMEOUT_MIN = _i("CYCLE_TIMEOUT_MIN", 15)

# Motor 1 — quando um preço é considerado "abaixo do normal"
DROP_PCT = _f("DROP_PCT", 0.20)            # 20% abaixo da mediana histórica (ou do mercado)
HISTORY_DAYS = _i("HISTORY_DAYS", 90)       # janela longa: pega a "promoção" que só desfaz um aumento
MARKET_FRESH_DAYS = _i("MARKET_FRESH_DAYS", 7)  # preço de outra loja vale como mercado por N dias
MAX_FAILURES = _i("MAX_FAILURES", 5)        # falhas seguidas antes de desativar a variação
MIN_HISTORY_POINTS = _i("MIN_HISTORY_POINTS", 3)

# Motor 2 — custos de revenda (ajuste conforme sua categoria/plano)
ML_FEE_PCT = _f("ML_FEE_PCT", 0.14)
ML_FIXED_FEE = _f("ML_FIXED_FEE", 6.0)
SHOPEE_FEE_PCT = _f("SHOPEE_FEE_PCT", 0.20)
SHOPEE_FIXED_FEE = _f("SHOPEE_FIXED_FEE", 4.0)
SHIPPING_COST = _f("SHIPPING_COST", 0.0)   # frete que você paga pra receber o produto
MIN_MARGIN_PCT = _f("MIN_MARGIN_PCT", 0.15)
MIN_PROFIT = _f("MIN_PROFIT", 20.0)
MATCH_THRESHOLD = _i("MATCH_THRESHOLD", 80)  # similaridade de título 0-100
REALERT_HOURS = _i("REALERT_HOURS", 24)

# Mercado Livre
ML_CLIENT_ID = os.getenv("ML_CLIENT_ID", "")
ML_CLIENT_SECRET = os.getenv("ML_CLIENT_SECRET", "")
ML_REDIRECT_URI = os.getenv("ML_REDIRECT_URI", "https://localhost/callback")

# Shopee Afiliados
SHOPEE_APP_ID = os.getenv("SHOPEE_APP_ID", "")
SHOPEE_SECRET = os.getenv("SHOPEE_SECRET", "")

# Telegram (direto no runner = fallback; produção via Worker)
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
# POST assinado no Worker: https://<worker>/internal/telegram/alert
TELEGRAM_WORKER_URL = os.getenv("TELEGRAM_WORKER_URL", "")

# Portal
PORTAL_TOKEN = os.getenv("PORTAL_TOKEN", "")
CORS_ORIGINS = [o for o in os.getenv("CORS_ORIGINS", "*").split(",") if o]

# Webhook Cron/DO → runner (mesmo secret no Wrangler RUNNER_WEBHOOK_SECRET)
RUNNER_WEBHOOK_SECRET = os.getenv("RUNNER_WEBHOOK_SECRET", "")

# MCP: liberar run_hunt_once (1/true/yes)
MCP_ALLOW_HUNT = os.getenv("MCP_ALLOW_HUNT", "").strip().lower() in ("1", "true", "yes")
# MCP HTTP OAuth / static bearer (see docs/MCP.md) — values read at request time via os.getenv:
# MCP_PUBLIC_BASE_URL, MCP_OAUTH_CLIENT_ID, MCP_OAUTH_PASSWORD, MCP_CLIENT_SECRET, MCP_HTTP

# Backup → Cloudflare R2 (S3 API). Vazio = só snapshot local.
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET = os.getenv("R2_BUCKET", "ofertas-backups")
R2_ENDPOINT = os.getenv("R2_ENDPOINT", "")  # opcional; default https://<account>.r2.cloudflarestorage.com
BACKUP_PREFIX = os.getenv("BACKUP_PREFIX", "backups")
BACKUP_RETAIN_COUNT = _i("BACKUP_RETAIN_COUNT", 7)
BACKUP_INTERVAL_HOURS = _i("BACKUP_INTERVAL_HOURS", 24)
