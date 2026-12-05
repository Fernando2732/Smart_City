from math import isfinite

import pandas as pd

from src.previsao import UNIDADES


class LoteInvalido(ValueError):
    pass


class Transform:

    def __init__(self):
        pass

    def transform_clima(self, data: dict) -> pd.DataFrame:
        dados_por_hora = data["hourly"]

        df = pd.DataFrame(dados_por_hora)

        df.rename(
            columns={
                "time": "data_hora",
                "temperature_2m": "temperatura",
                "relative_humidity_2m": "umidade",
                "rain": "chuva"
            },
            inplace=True
        )

        df["data_hora"] = pd.to_datetime(df["data_hora"])
        df["temperatura"] = df["temperatura"].astype(float)
        df["umidade"] = df["umidade"].astype(float)
        df["chuva"] = df["chuva"].astype(float)

        print("Dados transformados com sucesso!")
        return df

    def transform_previsao(self, documento: dict) -> pd.DataFrame:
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
