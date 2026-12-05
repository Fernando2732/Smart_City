from datetime import datetime, timedelta, timezone
from functools import cached_property
from typing import Any

import requests
from bson import ObjectId
from pymongo import MongoClient

from src.atlas import colecao_previsao, conectar_atlas, conectar_atlas_previsao
from src.previsao import ENDPOINT, FONTE, UNIDADES, Ponto


class Extract:
    CIDADES = {
        "sao_paulo": {"latitude": -23.5505, "longitude": -46.6333},
        "rio_de_janeiro": {"latitude": -22.9068, "longitude": -43.1729},
        "recife": {"latitude": -8.0476, "longitude": -34.8770},
        "brasilia": {"latitude": -15.7801, "longitude": -47.9292},
    }

    def __init__(self) -> None:
        self.base_url = "https://archive-api.open-meteo.com/v1/archive"
        self.hourly_variables = "temperature_2m,relative_humidity_2m,rain"
        self.timezone = "America/Sao_Paulo"

    @cached_property
    def client(self) -> MongoClient:
        return conectar_atlas()

    def close(self) -> None:
        if "client" in self.__dict__:
            self.client.close()

    def clima(self, cidade: str, data_inicio: str, data_fim: str) -> dict[str, Any]:
        cidade_formatada = cidade.lower().replace(" ", "_")
        if cidade_formatada not in self.CIDADES:
            raise ValueError(f"Cidade inválida: {cidade}")

        coords = self.CIDADES[cidade_formatada]
        params = {
            "latitude": coords["latitude"],
            "longitude": coords["longitude"],
            "start_date": data_inicio,
            "end_date": data_fim,
            "hourly": self.hourly_variables,
            "timezone": self.timezone,
        }
        response = requests.get(self.base_url, params=params, timeout=30)
        response.raise_for_status()

        print(f"Dados extraídos da API Open-Meteo (cidade: {cidade}).")
        return response.json()

    def extract_document_from_mongo(
        self,
        db_name: str,
        collection_name: str,
        document_id: ObjectId,
    ) -> dict[str, Any]:
        collection = self.client[db_name][collection_name]
        documento = collection.find_one({"_id": document_id})
        if documento is None:
            raise LookupError(
                f"Documento {document_id} não encontrado em "
                f"'{db_name}.{collection_name}'."
            )

        documento.pop("_id", None)
        print(f"Dados recuperados do Atlas: '{db_name}.{collection_name}'.")
        return documento

    def extract_collection_from_mongo(
        self, db_name: str, collection_name: str
    ) -> list[dict[str, Any]]:
        documentos = list(self.client[db_name][collection_name].find())
        print(f"Dados lidos da coleção '{collection_name}'.")
        return documentos

    def previsao(self, ponto: Ponto, horizonte_dias: int) -> dict[str, Any]:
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

    def ler_lote_previsao(self, lote: str, ponto: Ponto) -> dict[str, Any]:
        with conectar_atlas_previsao() as cliente:
            documento = colecao_previsao(cliente).find_one({"_id": lote})
        if documento is None or documento["ponto"]["id"] != ponto.id or documento["fonte"] != FONTE:
            raise LookupError("Lote bruto não encontrado para o ponto solicitado.")
        return documento
