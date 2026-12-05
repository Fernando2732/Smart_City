CREATE SCHEMA IF NOT EXISTS previsao;

CREATE TABLE IF NOT EXISTS previsao.ponto (
    id text PRIMARY KEY,
    municipio text NOT NULL,
    uf text NOT NULL,
    latitude double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    fuso text NOT NULL,
    raio_km double precision NOT NULL CHECK (raio_km > 0)
);

CREATE TABLE IF NOT EXISTS previsao.lote (
    id text PRIMARY KEY,
    ponto_id text NOT NULL REFERENCES previsao.ponto (id),
    fonte text NOT NULL,
    janela timestamptz NOT NULL,
    coletado_em timestamptz NOT NULL,
    UNIQUE (ponto_id, fonte, janela),
    UNIQUE (id, ponto_id)
);

CREATE INDEX IF NOT EXISTS lote_ultimo
    ON previsao.lote (ponto_id, janela DESC, coletado_em DESC, id DESC);

CREATE TABLE IF NOT EXISTS previsao.hora (
    lote_id text NOT NULL,
    ponto_id text NOT NULL,
    instante timestamptz NOT NULL,
    temperatura_c double precision,
    precipitacao_mm double precision CHECK (precipitacao_mm >= 0),
    probabilidade_pct double precision CHECK (probabilidade_pct BETWEEN 0 AND 100),
    PRIMARY KEY (lote_id, ponto_id, instante),
    FOREIGN KEY (lote_id, ponto_id) REFERENCES previsao.lote (id, ponto_id)
);

CREATE OR REPLACE VIEW previsao.leitura_horaria_v1 AS
SELECT p.id AS ponto_id, p.municipio, p.uf, p.latitude, p.longitude, p.fuso, p.raio_km,
       l.id AS lote_id, l.fonte, l.janela, l.coletado_em,
       h.instante, h.temperatura_c, h.precipitacao_mm, h.probabilidade_pct
FROM previsao.ponto p
LEFT JOIN LATERAL (
    SELECT * FROM previsao.lote
    WHERE ponto_id = p.id
    ORDER BY janela DESC, coletado_em DESC, id DESC
    LIMIT 1
) l ON true
LEFT JOIN previsao.hora h ON h.lote_id = l.id AND h.ponto_id = p.id;
