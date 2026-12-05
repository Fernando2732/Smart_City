"""Cadastro e parâmetros compartilhados da previsão do tempo."""

from dataclasses import dataclass
from datetime import datetime, timezone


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
