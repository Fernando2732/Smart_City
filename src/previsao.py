from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path

import pandas as pd
import psycopg
import requests
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.server_api import ServerApi

from src import config

FONTE = "Open-Meteo"
ENDPOINT = "https://api.open-meteo.com/v1/forecast"
UNIDADES = {"temperature_2m": "°C", "precipitation": "mm", "precipitation_probability": "%"}


@dataclass(frozen=True)
class Ponto:
    id: str
    municipio: str
    uf: str
    latitude: float
    longitude: float
    fuso: str
    raio_km: float


PONTOS = {
    "recife-pe": Ponto("recife-pe", "recife", "PE", -8.0476, -34.8770, "America/Recife", 20.0),
}


def janela_agendada(instante: datetime) -> datetime:
    if instante.tzinfo is None:
        raise ValueError("A janela deve ter fuso explícito.")
    utc = instante.astimezone(timezone.utc)
    return utc.replace(hour=utc.hour // 6 * 6, minute=0, second=0, microsecond=0)


def conectar_bronze():
    if not config.PREVISAO_MONGODB_URI:
        raise RuntimeError("Defina PREVISAO_MONGODB_URI.")
    return MongoClient(
        config.PREVISAO_MONGODB_URI, server_api=ServerApi("1"),
        tz_aware=True, serverSelectionTimeoutMS=10000,
    )


def colecao_bronze(cliente):
    return cliente[config.PREVISAO_MONGODB_DB]["previsao_bruta_v1"]


def coletar(ponto: Ponto, horizonte_dias: int) -> dict:
    inicio = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    fim = inicio + timedelta(days=horizonte_dias)
    params = {
        "latitude": ponto.latitude,
        "longitude": ponto.longitude,
        "hourly": ",".join(UNIDADES),
        "timezone": "GMT",
        "timeformat": "unixtime",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
        "start_hour": inicio.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": fim.strftime("%Y-%m-%dT%H:%M"),
    }
    resposta = requests.get(ENDPOINT, params=params, timeout=30)
    resposta.raise_for_status()
    return {
        "endpoint": ENDPOINT,
        "parametros": params,
        "coletado_em": datetime.now(timezone.utc),
        "inicio_previsto": inicio,
        "horizonte_dias": horizonte_dias,
        "resposta": resposta.json(),
    }


def obter_ou_coletar(colecao, ponto: Ponto, janela: datetime, horizonte_dias: int) -> str:
    lote = f"{ponto.id}:open-meteo:{janela:%Y%m%dT%H}Z"
    filtro = {"_id": lote}
    if colecao.find_one(filtro, {"_id": 1}) is None:
        if janela != janela_agendada(datetime.now(timezone.utc)):
            raise LookupError("Lote bruto ausente para a janela solicitada.")
        documento = coletar(ponto, horizonte_dias) | {
            "fonte": FONTE, "ponto": asdict(ponto), "janela": janela,
        }
        try:
            colecao.find_one_and_update(
                filtro, {"$setOnInsert": documento}, upsert=True,
                return_document=ReturnDocument.AFTER, projection={"_id": 1},
            )
        except DuplicateKeyError:
            if colecao.find_one(filtro, {"_id": 1}) is None:
                raise
    return lote


def ler_lote(colecao, lote: str, ponto: Ponto) -> dict:
    documento = colecao.find_one({"_id": lote})
    if documento is None or documento["ponto"]["id"] != ponto.id or documento["fonte"] != FONTE:
        raise LookupError("Lote bruto não encontrado para o ponto solicitado.")
    return documento


class LoteInvalido(ValueError):
    pass


def transformar(documento: dict) -> pd.DataFrame:
    dados = documento["resposta"]
    if not isinstance(dados, dict) or not isinstance(dados.get("hourly"), dict):
        raise LoteInvalido("Estrutura horária ausente.")
    unidades = dados.get("hourly_units")
    if (not isinstance(unidades, dict) or unidades.get("time") != "unixtime"
            or any(unidades.get(chave) != unidade for chave, unidade in UNIDADES.items())
            or dados.get("utc_offset_seconds") != 0):
        raise LoteInvalido("Unidades ou referência temporal inesperadas.")
    horas = dados["hourly"]
    tamanho = documento["horizonte_dias"] * 24 + 1
    colunas = ["time", *UNIDADES]
    if any(not isinstance(horas.get(c), list) or len(horas[c]) != tamanho for c in colunas):
        raise LoteInvalido("Vetores horários desalinhados ou horizonte incompleto.")
    inicio = int(documento["inicio_previsto"].timestamp())
    if any(type(t) is not int or t != inicio + i * 3600 for i, t in enumerate(horas["time"])):
        raise LoteInvalido("Horários duplicados, fora de ordem ou com lacunas.")
    for campo in UNIDADES:
        for valor in horas[campo]:
            if valor is None:
                continue
            if type(valor) not in (int, float) or not isfinite(valor):
                raise LoteInvalido(f"Valor inválido em {campo}.")
            if campo == "precipitation" and valor < 0:
                raise LoteInvalido("Precipitação negativa.")
            if campo == "precipitation_probability" and not 0 <= valor <= 100:
                raise LoteInvalido("Probabilidade fora de 0 a 100.")
    quadro = pd.DataFrame({campo: horas[campo] for campo in colunas})
    quadro["time"] = pd.to_datetime(quadro["time"], unit="s", utc=True)
    if quadro[list(UNIDADES)].isna().all().all():
        raise LoteInvalido("Lote sem nenhuma medição válida.")
    return quadro


def publicar(conexao, documento: dict, quadro: pd.DataFrame) -> None:
    lote = documento["_id"]
    ponto = documento["ponto"]["id"]
    with conexao.transaction(), conexao.cursor() as cursor:
        cursor.execute(
            """INSERT INTO previsao.lote (id, ponto_id, fonte, janela, coletado_em)
               VALUES (%s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING RETURNING id""",
            (lote, ponto, documento["fonte"], documento["janela"], documento["coletado_em"]),
        )
        if cursor.fetchone() is None:
            return
        cursor.executemany(
            """INSERT INTO previsao.hora
               (lote_id, ponto_id, instante, temperatura_c, precipitacao_mm, probabilidade_pct)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            [
                (lote, ponto, instante.to_pydatetime(),
                 *(None if pd.isna(v) else float(v) for v in valores))
                for instante, *valores in quadro.itertuples(index=False, name=None)
            ],
        )


def conectar_prata():
    if not config.PREVISAO_NEON_WRITE_URL:
        raise RuntimeError("Defina PREVISAO_NEON_WRITE_URL para o banco Neon da disciplina.")
    return psycopg.connect(config.PREVISAO_NEON_WRITE_URL, connect_timeout=10)


def instalar_esquema(conexao) -> None:
    sql = Path(__file__).resolve().parents[1] / "sql" / "previsao_v1.sql"
    with conexao.transaction(), conexao.cursor() as cursor:
        cursor.execute(sql.read_text(encoding="utf-8"))
        cursor.executemany(
            """INSERT INTO previsao.ponto (id, municipio, uf, latitude, longitude, fuso, raio_km)
               VALUES (%(id)s, %(municipio)s, %(uf)s, %(latitude)s, %(longitude)s, %(fuso)s, %(raio_km)s)
               ON CONFLICT (id) DO NOTHING""",
            [asdict(ponto) for ponto in PONTOS.values()],
        )
