import json
import os
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg
from bson import ObjectId
from psycopg import sql
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

from src import config
from src.atlas import colecao_previsao, conectar_atlas, conectar_atlas_previsao
from src.previsao import FONTE, PONTOS, Ponto, janela_agendada


class Load:
    def __init__(self) -> None:
        self.neon_url = config.NEON_DATABASE_URL

    @cached_property
    def client(self) -> MongoClient:
        return conectar_atlas()

    def close(self) -> None:
        if "client" in self.__dict__:
            self.client.close()

    def load_json(self, nome_arquivo: str, data: dict[str, Any]) -> None:
        os.makedirs("jsons", exist_ok=True)
        caminho = f"jsons/{nome_arquivo}.json"
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(data, arquivo, ensure_ascii=False, indent=2)
        print(f"Dados salvos em '{caminho}'.")

    def load_mongo(
        self, data: dict[str, Any], db_name: str, collection_name: str
    ) -> ObjectId:
        if not data:
            raise ValueError("Não há dados para inserir no MongoDB Atlas.")

        documento = data.copy()
        documento["data_extracao"] = datetime.now(timezone.utc)
        resultado = self.client[db_name][collection_name].insert_one(documento)
        print(f"Dados inseridos no Atlas: '{db_name}.{collection_name}'.")
        return resultado.inserted_id

    def load_neon(
        self,
        df: pd.DataFrame,
        cidade: str,
        nome_tabela: str = "historico_clima",
    ) -> None:
        if not self.neon_url:
            raise RuntimeError(
                "Defina NEON_DATABASE_URL (ou DATABASE_URL) no arquivo .env."
            )
        if df.empty:
            raise ValueError("Não há dados transformados para inserir no NeonDB.")

        colunas = ["data_hora", "temperatura", "umidade", "chuva"]
        ausentes = set(colunas) - set(df.columns)
        if ausentes:
            raise ValueError(f"Colunas ausentes para carga no Neon: {sorted(ausentes)}")

        def valor_python(valor: Any) -> Any:
            if pd.isna(valor):
                return None
            if isinstance(valor, pd.Timestamp):
                return valor.to_pydatetime()
            return valor.item() if hasattr(valor, "item") else valor

        registros = [
            (cidade, *(valor_python(valor) for valor in linha))
            for linha in df[colunas].itertuples(index=False, name=None)
        ]

        tabela = sql.Identifier(nome_tabela)
        criar_tabela = sql.SQL(
            """
            CREATE TABLE IF NOT EXISTS {} (
                id BIGSERIAL PRIMARY KEY,
                cidade VARCHAR(100) NOT NULL,
                data_hora TIMESTAMP NOT NULL,
                temperatura DOUBLE PRECISION,
                umidade DOUBLE PRECISION,
                chuva DOUBLE PRECISION,
                UNIQUE (cidade, data_hora)
            )
            """
        ).format(tabela)
        inserir = sql.SQL(
            """
            INSERT INTO {} (cidade, data_hora, temperatura, umidade, chuva)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (cidade, data_hora) DO UPDATE SET
                temperatura = EXCLUDED.temperatura,
                umidade = EXCLUDED.umidade,
                chuva = EXCLUDED.chuva
            """
        ).format(tabela)

        with psycopg.connect(self.neon_url) as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(criar_tabela)
                cursor.executemany(inserir, registros)

        print(
            f"{len(registros)} registros carregados no NeonDB "
            f"(tabela '{nome_tabela}')."
        )

    def load_previsao_mongo(
        self, ponto: Ponto, janela: datetime, coletar: Callable[[], dict[str, Any]],
    ) -> str:
        """Grava a coleta bruta uma vez por janela UTC."""
        lote = f"{ponto.id}:open-meteo:{janela:%Y%m%dT%H}Z"
        with conectar_atlas_previsao() as cliente:
            colecao = colecao_previsao(cliente)
            filtro = {"_id": lote}
            if colecao.find_one(filtro, {"_id": 1}) is None:
                if janela != janela_agendada(datetime.now(timezone.utc)):
                    raise LookupError("Lote bruto ausente para a janela solicitada.")
                documento = coletar() | {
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

    def conectar_previsao_neon(self) -> psycopg.Connection:
        if not config.PREVISAO_NEON_WRITE_URL:
            raise RuntimeError("Defina PREVISAO_NEON_WRITE_URL para o banco Neon da disciplina.")
        return psycopg.connect(config.PREVISAO_NEON_WRITE_URL, connect_timeout=10)

    def load_previsao_neon(
        self, conexao: psycopg.Connection, documento: dict, quadro: pd.DataFrame,
    ) -> None:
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

    def instalar_esquema_previsao(self, conexao: psycopg.Connection) -> None:
        esquema = Path(__file__).resolve().parents[1] / "sql" / "previsao_v1.sql"
        with conexao.transaction(), conexao.cursor() as cursor:
            cursor.execute(esquema.read_text(encoding="utf-8"))
            cursor.executemany(
                """INSERT INTO previsao.ponto (id, municipio, uf, latitude, longitude, fuso, raio_km)
                   VALUES (%(id)s, %(municipio)s, %(uf)s, %(latitude)s, %(longitude)s, %(fuso)s, %(raio_km)s)
                   ON CONFLICT (id) DO NOTHING""",
                [asdict(ponto) for ponto in PONTOS.values()],
            )
