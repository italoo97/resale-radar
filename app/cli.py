"""Linha de comando.

  python -m app.cli worker         # agendador de backup periódico (hunt via CF Cron+DO)
  python -m app.cli hunt-once      # um ciclo agora (manual)
  python -m app.cli sync-supabase  # upsert SQLite → Supabase
  python -m app.cli backup-r2      # snapshot local (+ upload R2 se creds)
  python -m app.cli ml-auth        # autoriza o Mercado Livre (1ª vez)
  python -m app.cli test-market "iphone 15 128gb"
  python -m app.cli test-telegram
"""
import json
import logging
import sys

from app import config, database as db, notifications as notifier
from app.backup import run_backup
from app.scraping import run_cycle
from app.sync import sync_to_supabase

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def worker() -> None:
    """Só backup periódico. O hunt é disparado pelo Cron + DO (ADR 001)."""
    from apscheduler.schedulers.blocking import BlockingScheduler
    sched = BlockingScheduler(timezone="America/Sao_Paulo")
    sched.add_job(
        run_backup, "interval", hours=config.BACKUP_INTERVAL_HOURS,
        max_instances=1, coalesce=True, id="backup-r2",
    )
    logging.info(
        "worker iniciado: backup a cada %d h (hunt via Cloudflare Cron+DO)",
        config.BACKUP_INTERVAL_HOURS,
    )
    sched.start()


def ml_auth() -> None:
    from app.marketplaces import mercadolivre as ml
    print("1) Abra no navegador e autorize:\n", ml.auth_url())
    code = input("2) Cole aqui o valor de ?code= da URL de retorno: ").strip()
    with db.connect() as conn:
        db.init(conn)
        ml.exchange_code(conn, code)
    print("OK, token salvo.")


def test_market(query: str) -> None:
    from app.marketplaces import MercadoLivre, Shopee
    with db.connect() as conn:
        db.init(conn)
        for m in (MercadoLivre(conn), Shopee()):
            if not m.enabled():
                print(f"{m.name}: não configurado")
                continue
            res = m.search(query, limit=10)
            print(f"\n{m.name}: {len(res)} resultados")
            for r in res:
                print(f"  R$ {r.price:>9.2f}  {r.title[:80]}")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "hunt-once"
    if cmd == "worker":
        worker()
    elif cmd == "hunt-once":
        # Última linha = JSON do resumo (lida por run_cycle_isolated).
        print(json.dumps(run_cycle(), ensure_ascii=False, default=str))
    elif cmd == "sync-supabase":
        print(sync_to_supabase())
    elif cmd == "backup-r2":
        print(run_backup())
    elif cmd == "ml-auth":
        ml_auth()
    elif cmd == "test-market":
        test_market(" ".join(sys.argv[2:]) or "fone bluetooth")
    elif cmd == "test-telegram":
        print("enviado" if notifier.send("✅ Bot de ofertas funcionando") else "falhou/desativado")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
