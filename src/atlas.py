from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import ConfigurationError
from pymongo.server_api import ServerApi

from src import config


def conectar_atlas() -> MongoClient:
    mongo_uri = config.MONGODB_URI
    if not mongo_uri:
        raise RuntimeError("Defina MONGODB_URI no arquivo .env.")

    try:
        return MongoClient(mongo_uri, server_api=ServerApi("1"))
    except ConfigurationError as erro:
        raise RuntimeError(
            "Não foi possível configurar a conexão com o Atlas. "
            "Confira se o cluster está ativo e copie a URI atual em Connect → Drivers "
            "para MONGODB_URI no arquivo .env."
        ) from erro


def conectar_atlas_previsao() -> MongoClient:
    if not config.PREVISAO_MONGODB_URI:
        raise RuntimeError("Defina PREVISAO_MONGODB_URI.")
    return MongoClient(
        config.PREVISAO_MONGODB_URI, server_api=ServerApi("1"),
        tz_aware=True, serverSelectionTimeoutMS=10000,
    )


def colecao_previsao(cliente: MongoClient) -> Collection:
    return cliente[config.PREVISAO_MONGODB_DB]["previsao_bruta_v1"]
