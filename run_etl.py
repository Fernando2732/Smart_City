import argparse
import sys

from orchestration_prefect import (
    agendar_etl_pernambuco,
    etl_cidades_flow,
    etl_clima_flow as executar_pipeline,
)
from src.extract import Extract


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Executa ou agenda a pipeline ETL de dados climáticos."
    )
    parser.add_argument(
        "--pernambuco",
        action="store_true",
        help="Executa a pipeline para todas as cidades de Pernambuco cadastradas.",
    )
    parser.add_argument(
        "--cidades",
        nargs="+",
        choices=sorted(Extract.CIDADES.keys()),
        help="Lista de cidades específicas para carregar.",
    )
    parser.add_argument(
        "--inicio",
        default="2024-01-01",
        help="Data inicial no formato YYYY-MM-DD (padrão: 2024-01-01).",
    )
    parser.add_argument(
        "--fim",
        default="2024-01-07",
        help="Data final no formato YYYY-MM-DD (padrão: 2024-01-07).",
    )
    parser.add_argument(
        "--agendar",
        action="store_true",
        help="Mantém o flow agendado com Prefect (cron).",
    )
    parser.add_argument(
        "--cron",
        default="0 6 * * *",
        help="Expressão cron usada com --agendar (padrão: '0 6 * * *').",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    argumentos = sys.argv[1:] if argv is None else argv
    if not argumentos:
        executar_pipeline()
        return

    args = criar_parser().parse_args(argumentos)
    cidades = args.cidades or (
        list(Extract.CIDADES_PERNAMBUCO) if args.pernambuco else None
    )

    if args.agendar:
        agendar_etl_pernambuco(
            cron=args.cron,
            cidades=cidades,
            data_inicio=args.inicio,
            data_fim=args.fim,
        )
        return

    if cidades and len(cidades) == 1:
        executar_pipeline(
            cidade=cidades[0],
            data_inicio=args.inicio,
            data_fim=args.fim,
        )
        return

    etl_cidades_flow(
        cidades=cidades,
        data_inicio=args.inicio,
        data_fim=args.fim,
    )


if __name__ == "__main__":
    main()
