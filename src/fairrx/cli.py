"""Linha de comando do FairRx.

    fairrx extrair      baixa CMED e compras para data/raw
    fairrx analisar     normaliza, casa e calcula os indícios (data/output)
    fairrx carregar     grava os resultados no PostgreSQL
    fairrx tudo         as três etapas em sequência
"""

from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

import yaml

CONFIG = Path("config") / "medicamentos.yml"  # relativo à pasta onde o comando roda


def _args() -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="fairrx", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("etapa", choices=["extrair", "analisar", "carregar", "tudo"])
    p.add_argument("--dados", type=Path, default=Path("data"), help="pasta de dados (padrão: ./data)")
    p.add_argument("--dias", type=int, default=180, help="janela de compras em dias (padrão: 180)")
    p.add_argument("--config", type=Path, default=CONFIG, help="lista de medicamentos")
    p.add_argument("--db-url", default=None, help="URL do PostgreSQL (ou variável FAIRRX_DB_URL)")
    return p.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = _args()
    raw, out = args.dados / "raw", args.dados / "output"

    if args.etapa in ("extrair", "tudo"):
        from fairrx.extract import cmed, compras

        nomes = yaml.safe_load(args.config.read_text(encoding="utf-8"))["medicamentos"]
        fim = date.today()
        cmed.extrair(raw / "cmed_pmvg.csv")
        compras.extrair(nomes, fim - timedelta(days=args.dias), fim, raw / "compras.csv")

    if args.etapa in ("analisar", "tudo"):
        from fairrx import pipeline

        pipeline.analisar(raw, out, args.dias)

    if args.etapa in ("carregar", "tudo"):
        import os

        from fairrx.load import postgres

        url = args.db_url or os.environ.get("FAIRRX_DB_URL")
        if not url:
            raise SystemExit("Informe --db-url ou a variável FAIRRX_DB_URL")
        postgres.carregar(out, url)


if __name__ == "__main__":
    main()
