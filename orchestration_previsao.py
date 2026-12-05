import argparse
from datetime import datetime, timezone

from prefect import flow, get_run_logger, task
from prefect.runtime import flow_run
from prefect.schedules import Cron

from src import previsao


@task(retries=3, retry_delay_seconds=10, persist_result=False)
def gravar_bronze(ponto_id: str, janela: datetime, horizonte_dias: int) -> str:
    try:
        with previsao.conectar_bronze() as cliente:
            return previsao.obter_ou_coletar(
                previsao.colecao_bronze(cliente), previsao.PONTOS[ponto_id], janela, horizonte_dias,
            )
    except Exception as erro:
        raise RuntimeError(f"Falha de coleta/bronze para {ponto_id}: {type(erro).__name__}") from None


@task(persist_result=False)
def transformar_bronze(ponto_id: str, lote: str):
    logger = get_run_logger()
    try:
        with previsao.conectar_bronze() as cliente:
            documento = previsao.ler_lote(
                previsao.colecao_bronze(cliente), lote, previsao.PONTOS[ponto_id],
            )
    except Exception as erro:
        raise RuntimeError(f"Falha de leitura bronze para {lote}: {type(erro).__name__}") from None

    try:
        quadro = previsao.transformar(documento)
    except (KeyError, ValueError, TypeError, OverflowError) as erro:
        motivo = str(erro) if isinstance(erro, previsao.LoteInvalido) else type(erro).__name__
        logger.error("ponto=%s lote=%s falhas_validacao=1 motivo=%s", ponto_id, lote, motivo)
        raise ValueError("O lote bruto falhou na validação.") from None
    logger.info("ponto=%s lote=%s linhas=%s ausencias=%s falhas_validacao=0",
                ponto_id, lote, len(quadro), quadro[list(previsao.UNIDADES)].isna().sum().to_dict())
    return documento, quadro


@task(retries=3, retry_delay_seconds=10, persist_result=False)
def publicar_prata(documento, quadro) -> None:
    try:
        with previsao.conectar_prata() as conexao:
            previsao.publicar(conexao, documento, quadro)
    except Exception as erro:
        raise RuntimeError(f"Falha de publicação: {type(erro).__name__}") from None


@flow(name="Previsao Balaio", persist_result=False)
def previsao_flow(
    ponto_id: str = "recife-pe", horizonte_dias: int = 7,
    janela: datetime | None = None, lote: str | None = None,
) -> None:
    if ponto_id not in previsao.PONTOS or not 1 <= horizonte_dias <= 15:
        raise ValueError("Informe um ponto cadastrado e horizonte de 1 a 15 dias.")
    if janela is not None and lote is not None:
        raise ValueError("Informe somente janela ou lote.")
    if lote is None:
        instante = janela or flow_run.scheduled_start_time or datetime.now(timezone.utc)
        lote = gravar_bronze(ponto_id, previsao.janela_agendada(instante), horizonte_dias)
    documento, quadro = transformar_bronze(ponto_id, lote)
    publicar_prata(documento, quadro)
    get_run_logger().info("ponto=%s lote=%s linhas=%s publicação concluída", ponto_id, lote, len(quadro))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument("--serve", action="store_true")
    modos.add_argument("--instalar-esquema", action="store_true")
    modos.add_argument("--lote")
    modos.add_argument("--janela", type=datetime.fromisoformat)
    parser.add_argument("--ponto", default="recife-pe")
    parser.add_argument("--dias", type=int, default=7)
    args = parser.parse_args()
    if args.instalar_esquema:
        try:
            with previsao.conectar_prata() as conexao:
                previsao.instalar_esquema(conexao)
        except Exception as erro:
            raise SystemExit(f"Falha ao instalar esquema: {type(erro).__name__}") from None
    elif args.serve:
        previsao_flow.serve(
            name=f"{args.ponto}-a-cada-seis-horas",
            schedules=[Cron("0 */6 * * *", timezone="UTC")],
            parameters={"ponto_id": args.ponto, "horizonte_dias": args.dias},
        )
    else:
        previsao_flow(args.ponto, args.dias, janela=args.janela, lote=args.lote)
