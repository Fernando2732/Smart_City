import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg
from psycopg.conninfo import conninfo_to_dict

from src import previsao

PONTO = previsao.PONTOS["recife-pe"]
INICIO = datetime(2026, 12, 5, 15, tzinfo=timezone.utc)


def documento(lote="lote-novo", janela=INICIO):
    return {
        "_id": lote,
        "ponto": {"id": PONTO.id},
        "janela": janela,
        "coletado_em": janela + timedelta(minutes=15),
        "fonte": previsao.FONTE,
        "inicio_previsto": INICIO,
        "horizonte_dias": 1,
        "resposta": {
            "utc_offset_seconds": 0,
            "hourly_units": {"time": "unixtime", **previsao.UNIDADES},
            "hourly": {
                "time": [int(INICIO.timestamp()) + i * 3600 for i in range(25)],
                "temperature_2m": [None] + [27.5] * 24,
                "precipitation": [None] + [0] * 24,
                "precipitation_probability": [80] * 24 + [None],
            },
        },
    }


class PrevisaoTest(unittest.TestCase):
    def test_rele_exatamente_o_lote_solicitado(self):
        bruto = documento("antigo")
        colecao = Mock()
        colecao.find_one.return_value = bruto
        self.assertIs(previsao.ler_lote(colecao, "antigo", PONTO), bruto)
        colecao.find_one.assert_called_once_with({"_id": "antigo"})

    def test_mesma_janela_reutiliza_bronze_e_nova_janela_cria_lote(self):
        bruto = documento()
        colecao = Mock()
        colecao.find_one.side_effect = [None, {"_id": "existente"}, None]
        nova_janela = INICIO + timedelta(hours=6)
        with patch.object(previsao, "coletar", return_value=bruto) as coletar, \
                patch.object(previsao, "janela_agendada", side_effect=[INICIO, nova_janela]):
            primeiro = previsao.obter_ou_coletar(colecao, PONTO, INICIO, 1)
            repetido = previsao.obter_ou_coletar(colecao, PONTO, INICIO, 1)
            novo = previsao.obter_ou_coletar(colecao, PONTO, nova_janela, 1)
        self.assertEqual(primeiro, repetido)
        self.assertNotEqual(primeiro, novo)
        self.assertEqual(coletar.call_count, 2)
        self.assertEqual(colecao.find_one_and_update.call_count, 2)
        self.assertIn("$setOnInsert", colecao.find_one_and_update.call_args.args[1])

    def test_preserva_zero_ausencia_e_converte_fuso(self):
        quadro = previsao.transformar(documento())
        self.assertEqual(len(quadro), 25)
        self.assertTrue(pd.isna(quadro.loc[0, "precipitation"]))
        self.assertEqual(quadro.loc[1, "precipitation"], 0)
        self.assertEqual(quadro.loc[0, "time"], INICIO)
        self.assertEqual(quadro.loc[0, "time"].tz_convert(ZoneInfo(PONTO.fuso)).hour, 12)
        self.assertEqual(previsao.janela_agendada(INICIO.astimezone(ZoneInfo(PONTO.fuso))).hour, 12)

    def test_rejeita_horizonte_vetores_unidades_e_valores_invalidos(self):
        for chave, valor in (
            ("time", [int(INICIO.timestamp())] * 25),
            ("time", [int(INICIO.timestamp()) + i * 3600 for i in range(24)]),
            ("temperature_2m", [True] * 25),
            ("precipitation", [-1] * 25),
            ("precipitation_probability", [101] * 25),
        ):
            with self.subTest(chave=chave, valor=valor[0]):
                bruto = documento()
                bruto["resposta"]["hourly"][chave] = valor
                with self.assertRaises(ValueError):
                    previsao.transformar(bruto)
        bruto = documento()
        bruto["resposta"]["hourly_units"]["precipitation"] = "inch"
        with self.assertRaises(ValueError):
            previsao.transformar(bruto)

    @unittest.skipUnless(os.getenv("PREVISAO_TEST_POSTGRES_URL"), "PostgreSQL de teste opcional")
    def test_publicacao_atomica_repeticao_precedencia_e_nulos_no_postgres(self):
        dsn = os.environ["PREVISAO_TEST_POSTGRES_URL"]
        parametros = conninfo_to_dict(dsn)
        self.assertEqual(parametros["host"], "127.0.0.1")
        self.assertEqual(parametros["dbname"], "smart_city_test")
        novo = documento()
        antigo = documento("lote-antigo", INICIO - timedelta(hours=6))
        com_erro = documento("lote-erro", INICIO + timedelta(hours=6))
        with psycopg.connect(dsn) as con:
            # Sem commit, inclusive ao criar o schema, para manter o banco isolado entre testes.
            with con.transaction(force_rollback=True):
                previsao.instalar_esquema(con)
                for bruto in (novo, novo, antigo):
                    previsao.publicar(con, bruto, previsao.transformar(bruto))
                quadro = previsao.transformar(com_erro)
                quadro.loc[0, "precipitation"] = -1
                with self.assertRaises(psycopg.errors.CheckViolation):
                    previsao.publicar(con, com_erro, quadro)
                self.assertEqual(con.execute("SELECT count(*) FROM previsao.lote").fetchone(), (2,))
                self.assertEqual(con.execute("SELECT count(*) FROM previsao.hora").fetchone(), (50,))
                linhas = con.execute(
                    """SELECT lote_id, precipitacao_mm FROM previsao.leitura_horaria_v1
                       WHERE ponto_id = %s ORDER BY instante""", (PONTO.id,),
                ).fetchall()
                self.assertEqual(linhas, [("lote-novo", None)] + [("lote-novo", 0.0)] * 24)
                novo = documento("lote-seguinte", INICIO + timedelta(hours=12))
                previsao.publicar(con, novo, previsao.transformar(novo))
                self.assertEqual(con.execute(
                    "SELECT DISTINCT lote_id FROM previsao.leitura_horaria_v1"
                ).fetchall(), [("lote-seguinte",)])
