import asyncio

from fastmcp import Client

from servidor import mcp


async def main() -> None:
    async with Client(mcp) as cliente:
        print("Ferramentas disponíveis")
        for ferramenta in await cliente.list_tools():
            print(f"- {ferramenta.name}")

        tabelas = await cliente.call_tool("listar_tabelas", {})
        print("\nTabelas", tabelas.data)
        if "historico_clima" in tabelas.data:
            total = await cliente.call_tool("contar_linhas", {"tabela": "historico_clima"})
            print("Total de linhas em historico_clima", total.data)

        pergunta = input("\nFaça uma pergunta sobre o banco (ou pressione Enter para sair)\n")
        if pergunta.strip():
            resultado = await cliente.call_tool("perguntar_ao_banco", {"pergunta": pergunta})
            print("\nSQL gerado\n" + resultado.data["sql"])
            print("\nResposta\n" + resultado.data["resposta"])


if __name__ == "__main__":
    asyncio.run(main())
