from typing import Any

from fastmcp import FastMCP

from src import config
from src.assistente import AssistenteGPT
from src.banco import BancoComLimite

banco = BancoComLimite(config.NEON_DATABASE_URL)
gpt = AssistenteGPT(config.GPT) if config.GPT else None
mcp = FastMCP("Smart City Neon + GPT")


@mcp.tool
def listar_tabelas() -> list[str]:
    return banco.listar_tabelas()


@mcp.tool
def descrever_tabela(tabela: str) -> list[dict[str, str]]:
    return banco.descrever_tabela(tabela)


@mcp.tool
def contar_linhas(tabela: str) -> int:
    return banco.contar_linhas(tabela)


@mcp.tool
def executar_select(sql: str) -> list[dict[str, Any]]:
    return banco.consultar(sql)


@mcp.tool
def perguntar_ao_banco(pergunta: str) -> dict[str, Any]:
    if gpt is None:
        raise RuntimeError("Defina GPT ou OPENAI_API_KEY no arquivo .env.")
    consulta = gpt.gerar_sql(pergunta, banco.esquema_completo())
    dados = banco.consultar(consulta)
    resposta = gpt.explicar_resultado(pergunta, dados)
    return {"sql": consulta, "dados": dados, "resposta": resposta}


if __name__ == "__main__":
    mcp.run(transport="stdio")
