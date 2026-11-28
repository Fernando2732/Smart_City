import re
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


class BancoNeon:
    def __init__(self, url_conexao: str | None) -> None:
        self.url_conexao = url_conexao

    def _conectar(self) -> psycopg.Connection[dict[str, Any]]:
        if not self.url_conexao:
            raise RuntimeError("Defina NEON_DATABASE_URL no arquivo .env.")
        conexao = psycopg.connect(self.url_conexao, row_factory=dict_row, connect_timeout=10)
        conexao.read_only = True
        return conexao

    def _executar(
        self,
        consulta: str | sql.Composable,
        parametros: tuple[Any, ...] | None = None,
        *,
        limite: int | None = None,
    ) -> list[dict[str, Any]]:
        with self._conectar() as conexao, conexao.cursor() as cursor:
            cursor.execute(consulta, parametros, prepare=True)
            if limite is None:
                return cursor.fetchall()
            return cursor.fetchmany(limite)

    def _consultar_select(
        self, consulta: str, *, limite: int | None = None
    ) -> list[dict[str, Any]]:
        if not re.match(r"\s*(SELECT|WITH)\b", consulta, flags=re.IGNORECASE):
            raise ValueError("Envie uma consulta SELECT, com ou sem cláusula WITH.")
        return self._executar(consulta, limite=limite)

    def consultar(self, consulta: str) -> list[dict[str, Any]]:
        return self._consultar_select(consulta)

    def listar_tabelas(self) -> list[str]:
        linhas = self._executar(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """
        )
        return [linha["table_name"] for linha in linhas]

    def descrever_tabela(self, tabela: str) -> list[dict[str, str]]:
        return self._executar(
            """
            SELECT column_name AS coluna, data_type AS tipo
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
            """,
            (tabela,),
        )

    def esquema_completo(self) -> str:
        descricoes = []
        for tabela in self.listar_tabelas():
            colunas = self.descrever_tabela(tabela)
            tipos = ", ".join(
                f"{coluna['coluna']} ({coluna['tipo']})" for coluna in colunas
            )
            descricoes.append(f"- public.{tabela}: {tipos}")
        return "\n".join(descricoes)

    def contar_linhas(self, tabela: str) -> int:
        if tabela not in self.listar_tabelas():
            raise ValueError(f"Tabela '{tabela}' não encontrada no schema public.")
        consulta = sql.SQL("SELECT COUNT(*) AS total FROM {}").format(
            sql.Identifier("public", tabela)
        )
        return self._executar(consulta)[0]["total"]


class BancoComLimite(BancoNeon):
    def consultar(self, consulta: str) -> list[dict[str, Any]]:
        return self._consultar_select(consulta, limite=10)
