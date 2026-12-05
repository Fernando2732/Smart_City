import os
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock, call, patch
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg
from psycopg.conninfo import conninfo_to_dict
from prefect.settings import PREFECT_SERVER_ANALYTICS_ENABLED, temporary_settings
from prefect.testing.utilities import prefect_test_harness

import orchestration_previsao as orchestration
from src import config
from src.extract import Extract
from src.load import Load
from src.previsao import ENDPOINT, FONTE, PONTOS, UNIDADES, janela_agendada
from src.transform import Transform

PONTO = PONTOS["recife-pe"]
INICIO = datetime(2026, 12, 5, 15, tzinfo=timezone.utc)


def documento(lote="lote-novo", janela=INICIO):
    return {
        "_id": lote,
        "ponto": {"id": PONTO.id},
        "janela": janela,
        "coletado_em": janela + timedelta(minutes=15),
        "fonte": FONTE,
        "inicio_previsto": INICIO,
        "horizonte_dias": 1,
        "resposta": {
            "utc_offset_seconds": 0,
            "hourly_units": {"time": "unixtime", **UNIDADES},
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
        with patch("src.extract.conectar_atlas_previsao"), patch(
            "src.extract.colecao_previsao", return_value=colecao,
        ):
            self.assertIs(Extract().ler_lote_previsao("antigo", PONTO), bruto)
        colecao.find_one.assert_called_once_with({"_id": "antigo"})

    def test_mesma_janela_reutiliza_bronze_e_nova_janela_cria_lote(self):
        bruto = documento()
        colecao = Mock()
        colecao.find_one.side_effect = [None, {"_id": "existente"}, None]
        nova_janela = INICIO + timedelta(hours=6)
        coletar = Mock(return_value=bruto)
        loader = Load()
        with (
            patch("src.load.conectar_atlas_previsao"),
            patch("src.load.colecao_previsao", return_value=colecao),
            patch("src.load.janela_agendada", side_effect=[INICIO, nova_janela]),
        ):
            primeiro = loader.load_previsao_mongo(PONTO, INICIO, coletar)
            repetido = loader.load_previsao_mongo(PONTO, INICIO, coletar)
            novo = loader.load_previsao_mongo(PONTO, nova_janela, coletar)
        self.assertEqual(primeiro, repetido)
        self.assertNotEqual(primeiro, novo)
        self.assertEqual(coletar.call_count, 2)
        self.assertEqual(colecao.find_one_and_update.call_count, 2)
        self.assertIn("$setOnInsert", colecao.find_one_and_update.call_args.args[1])

    def test_preserva_zero_ausencia_e_converte_fuso(self):
        quadro = Transform().transform_previsao(documento())
        self.assertEqual(len(quadro), 25)
        self.assertTrue(pd.isna(quadro.loc[0, "precipitation"]))
        self.assertEqual(quadro.loc[1, "precipitation"], 0)
        self.assertEqual(quadro.loc[0, "time"], INICIO)
        self.assertEqual(quadro.loc[0, "time"].tz_convert(ZoneInfo(PONTO.fuso)).hour, 12)
        self.assertEqual(janela_agendada(INICIO.astimezone(ZoneInfo(PONTO.fuso))).hour, 12)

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
                    Transform().transform_previsao(bruto)
        bruto = documento()
        bruto["resposta"]["hourly_units"]["precipitation"] = "inch"
        with self.assertRaises(ValueError):
            Transform().transform_previsao(bruto)

    @unittest.skipUnless(os.getenv("PREVISAO_TEST_POSTGRES_URL"), "PostgreSQL de teste opcional")
    def test_publicacao_atomica_repeticao_precedencia_e_nulos_no_postgres(self):
        dsn = os.environ["PREVISAO_TEST_POSTGRES_URL"]
        parametros = conninfo_to_dict(dsn)
        self.assertEqual(parametros["host"], "127.0.0.1")
        self.assertEqual(parametros["dbname"], "smart_city_test")
        novo = documento()
        antigo = documento("lote-antigo", INICIO - timedelta(hours=6))
        com_erro = documento("lote-erro", INICIO + timedelta(hours=6))
        loader, transformador = Load(), Transform()
        with psycopg.connect(dsn) as con:
            # Sem commit, inclusive ao criar o schema, para manter o banco isolado entre testes.
            with con.transaction(force_rollback=True):
                loader.instalar_esquema_previsao(con)
                for bruto in (novo, novo, antigo):
                    loader.load_previsao_neon(con, bruto, transformador.transform_previsao(bruto))
                quadro = transformador.transform_previsao(com_erro)
                quadro.loc[0, "precipitation"] = -1
                with self.assertRaises(psycopg.errors.CheckViolation):
                    loader.load_previsao_neon(con, com_erro, quadro)
                self.assertEqual(con.execute("SELECT count(*) FROM previsao.lote").fetchone(), (2,))
                self.assertEqual(con.execute("SELECT count(*) FROM previsao.hora").fetchone(), (50,))
                linhas = con.execute(
                    """SELECT lote_id, precipitacao_mm FROM previsao.leitura_horaria_v1
                       WHERE ponto_id = %s ORDER BY instante""", (PONTO.id,),
                ).fetchall()
                self.assertEqual(linhas, [("lote-novo", None)] + [("lote-novo", 0.0)] * 24)
                novo = documento("lote-seguinte", INICIO + timedelta(hours=12))
                loader.load_previsao_neon(con, novo, transformador.transform_previsao(novo))
                self.assertEqual(con.execute(
                    "SELECT DISTINCT lote_id FROM previsao.leitura_horaria_v1"
                ).fetchall(), [("lote-seguinte",)])


class FluxoPrevisaoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(temporary_settings(updates={PREFECT_SERVER_ANALYTICS_ENABLED: False}))
        cls.enterClassContext(prefect_test_harness(server_startup_timeout=60))

    def setUp(self):
        contexts = self.enterContext(ExitStack())
        self.janela = janela_agendada(INICIO)
        self.lote = f"{PONTO.id}:open-meteo:{self.janela:%Y%m%dT%H}Z"

        contexts.enter_context(patch.multiple(
            config,
            PREVISAO_MONGODB_URI="mongodb://127.0.0.1:27017",
            PREVISAO_MONGODB_DB="smart_city_test",
            PREVISAO_NEON_WRITE_URL="postgresql://127.0.0.1/smart_city_test",
        ))
        relogio = contexts.enter_context(patch("src.extract.datetime", wraps=datetime))
        relogio.now.return_value = INICIO
        contexts.enter_context(patch("src.load.janela_agendada", return_value=self.janela))

        self.http = contexts.enter_context(patch("src.extract.requests.get"))
        self.http.return_value.json.return_value = documento()["resposta"]
        self.bruto = documento(lote=self.lote, janela=self.janela)
        self.bruto["resposta"]["hourly"]["temperature_2m"][1] = 29.5
        self.mongo = contexts.enter_context(patch("src.atlas.MongoClient"))
        self.colecao = Mock()
        self.mongo.return_value.__enter__.return_value = {
            "smart_city_test": {"previsao_bruta_v1": self.colecao},
        }
        self.colecao.find_one.side_effect = [None, self.bruto]

        self.postgres = contexts.enter_context(patch("src.load.psycopg.connect"))
        self.conexao = MagicMock()
        self.postgres.return_value = self.conexao
        con = self.conexao.__enter__.return_value
        self.cursor = con.cursor.return_value.__enter__.return_value
        self.cursor.fetchone.return_value = (self.lote,)

    def test_fluxo_coleta_publica_o_lote_relido_e_preserva_ausencias(self):
        estado = orchestration.previsao_flow(janela=INICIO, horizonte_dias=1, return_state=True)

        self.assertTrue(estado.is_completed())
        self.http.assert_called_once()
        self.assertEqual(self.http.call_args.args, (ENDPOINT,))
        params = self.http.call_args.kwargs["params"]
        self.assertEqual(params["hourly"], ",".join(UNIDADES))
        self.assertEqual(params["start_hour"], "2026-12-05T15:00")
        self.assertEqual(params["end_hour"], "2026-12-06T15:00")
        filtro = {"_id": self.lote}
        self.assertEqual(self.colecao.find_one.call_args_list, [call(filtro, {"_id": 1}), call(filtro)])
        self.colecao.find_one_and_update.assert_called_once()
        seletor, gravacao = self.colecao.find_one_and_update.call_args.args
        self.assertEqual(seletor, filtro)
        self.assertEqual(gravacao["$setOnInsert"]["resposta"], self.http.return_value.json.return_value)

        parametros_lote = self.cursor.execute.call_args.args[1]
        self.assertEqual(parametros_lote[:4], (self.lote, PONTO.id, FONTE, self.janela))
        registros = self.cursor.executemany.call_args.args[1]
        self.assertEqual(len(registros), 25)
        self.assertEqual(registros[0], (self.lote, PONTO.id, INICIO, None, None, 80.0))
        self.assertEqual(registros[1][3:], (29.5, 0.0, 80.0))

    def test_reprocessamento_le_exatamente_o_lote_e_ignora_publicacao_repetida(self):
        self.colecao.find_one.side_effect = [self.bruto]
        self.cursor.fetchone.return_value = None

        estado = orchestration.previsao_flow(lote=self.lote, return_state=True)

        self.assertTrue(estado.is_completed())
        self.http.assert_not_called()
        self.colecao.find_one.assert_called_once_with({"_id": self.lote})
        self.colecao.find_one_and_update.assert_not_called()
        self.cursor.execute.assert_called_once()
        self.cursor.executemany.assert_not_called()

    def test_lote_invalido_interrompe_o_fluxo_antes_do_postgres(self):
        self.bruto["resposta"]["hourly"]["precipitation_probability"][0] = 101

        estado = orchestration.previsao_flow(janela=INICIO, horizonte_dias=1, return_state=True)

        self.assertTrue(estado.is_failed())
        with self.assertRaisesRegex(ValueError, "lote bruto falhou na validação"):
            estado.result()
        self.colecao.find_one_and_update.assert_called_once()
        self.postgres.assert_not_called()

    def test_retry_no_postgres_nao_repete_a_coleta_nem_a_leitura_do_atlas(self):
        self.postgres.side_effect = [ConnectionError("PostgreSQL indisponível"), self.conexao]
        tarefa = orchestration.publicar_prata.with_options(retry_delay_seconds=0)
        with patch.object(orchestration, "publicar_prata", tarefa):
            estado = orchestration.previsao_flow(janela=INICIO, horizonte_dias=1, return_state=True)

        self.assertTrue(estado.is_completed())
        self.assertEqual(self.postgres.call_count, 2)
        self.http.assert_called_once()
        self.colecao.find_one_and_update.assert_called_once()
        self.assertEqual(self.colecao.find_one.call_count, 2)
        self.cursor.executemany.assert_called_once()
