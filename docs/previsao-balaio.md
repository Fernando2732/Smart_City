# Previsão meteorológica para o Balaio

O piloto usa o ponto recife-pe (-8,0476, -34,8770), fuso America/Recife e cobertura de até 20 km, dentro do município de Recife e da UF PE quando informada. O cadastro fica em src/previsao.py e é instalado no Neon. A previsão representa uma referência regional.

## Etapas da pipeline

- `Extract.previsao` consulta a Open-Meteo. `Extract.ler_lote_previsao` recupera a coleta exata do Atlas pelo ID do lote.
- `Transform.transform_previsao` valida a estrutura, as unidades e o horizonte da coleta e monta o DataFrame horário.
- `Load.load_previsao_mongo` grava ou reutiliza o lote bruto da janela. `Load.load_previsao_neon` publica o lote validado no Neon em uma transação.

O Prefect coordena essas chamadas. O fluxo histórico utiliza as mesmas classes com seus métodos de histórico.

## Configuração

No .env do Smart_City, configure PREVISAO_MONGODB_URI com uma credencial Atlas capaz de ler e inserir na coleção previsao_bruta_v1. PREVISAO_MONGODB_DB usa cidade_inteligente por padrão. Configure PREVISAO_NEON_WRITE_URL com a conexão de escrita do **mesmo banco** que contém historico_clima, com TLS. Use o .env.example como referência.

Com o ambiente Python do Smart_City ativo, instale o esquema pela conta responsável pela estrutura:

    python orchestration_previsao.py --instalar-esquema

O comando aplica sql/previsao_v1.sql e cadastra o ponto. A instalação é repetível. Alterações futuras no cadastro devem ser aplicadas explicitamente como migração. A credencial usada pelas execuções só precisa de USAGE no schema, SELECT nas colunas de lote usadas no conflito/retorno e INSERT nas tabelas lote e hora. A conta que executa a instalação precisa criar o schema e seus objetos. O banco de eventos e seu Flyway são independentes.

Crie uma conta PostgreSQL dedicada de login usando o SQL Editor ou uma conexão administrativa. Escolha a senha no gerenciador de segredos. Use uma conta comum, sem associação a papéis proprietários ou administrativos. Para uma conta chamada balaio_previsao_leitor:

    GRANT USAGE ON SCHEMA previsao TO balaio_previsao_leitor;
    GRANT SELECT ON previsao.leitura_horaria_v1 TO balaio_previsao_leitor;

Conectado como esse leitor, confirme que um SELECT na view funciona e que consultar ou escrever diretamente nas tabelas da prata retorna erro de permissão. Confira também as permissões herdadas e as concedidas a PUBLIC no banco da disciplina.

## Execução manual e Prefect

Para executar com a janela corrente:

    python orchestration_previsao.py

Para executar de novo usando o documento original, copie o ID do log:

    python orchestration_previsao.py --lote recife-pe:open-meteo:20261205T00Z

Para buscar uma janela existente, use --janela com fuso explícito. Um slot passado sem documento gera erro. Ajuste --ponto e --dias quando fizer sentido. Dentro de uma janela já coletada, o horizonte e a resposta ficam fixos no documento original.

Para a execução contínua, abra dois terminais no Smart_City. Inicie `prefect server start` no primeiro. No segundo, configure PREFECT_API_URL=http://127.0.0.1:4200/api e execute:

    python orchestration_previsao.py --serve

Mantenha o segundo terminal ativo. O deployment recife-pe-a-cada-seis-horas agenda 00h, 06h, 12h e 18h UTC. Na UI em http://127.0.0.1:4200, consulte o deployment, confira as próximas execuções e confirme o estado Completed e os logs de uma execução acionada pelo cron. Use Run para disparar o mesmo fluxo manualmente. O horário programado define a chave de janela, a extração real define a atualidade. Se existir uma falha após a captura, reexecute pelo ID do lote.

## Rastreabilidade

A coleta usa a API de previsão da Open-Meteo. Solicita celsius, mm e probabilidade de precipitação, com carimbos Unix em UTC. Para sete dias, são 169 carimbos desde o começo da hora corrente, incluindo o fim da última hora. A temperatura é instantânea. Para chuva e probabilidade o carimbo indica o fim da hora anterior.

No MongoDB, conecte-se ao banco configurado e consulte o documento exato:

    const carga = db.previsao_bruta_v1.findOne({_id: "<ID do log>"})
    carga.ponto
    carga.coletado_em
    carga.resposta.hourly.time.length
    const i = carga.resposta.hourly.time.indexOf(Date.parse("2026-12-06T18:00:00Z") / 1000)
    if (i >= 0) printjson({
      carimbo: carga.resposta.hourly.time[i],
      temperatura: carga.resposta.hourly.temperature_2m[i],
      precipitacao: carga.resposta.hourly.precipitation[i],
      probabilidade: carga.resposta.hourly.precipitation_probability[i]
    })

No Neon, a conta de escrita ou auditoria pode consultar o lote e a linha:

    SELECT l.id, l.janela, l.coletado_em, count(h.instante)
    FROM previsao.lote l JOIN previsao.hora h ON h.lote_id = l.id
    WHERE l.id = '<ID do log>'
    GROUP BY l.id;

    SELECT ponto_id, lote_id, coletado_em, instante,
           temperatura_c, precipitacao_mm, probabilidade_pct
    FROM previsao.leitura_horaria_v1
    WHERE ponto_id = 'recife-pe' AND instante = '2026-12-06T18:00:00Z';

Repetir o lote deve manter um documento e o mesmo número de linhas. Após a próxima janela, confira o novo ID na view e repita o lote anterior. O lote novo continua visível por precedência de janela, inclusive quando um lote anterior foi publicado com atraso. A transação torna visíveis os metadados e todas as horas juntas. Um lote inválido permanece auditável no bronze e gera falha no Prefect. Use novas janelas para novas capturas.

Para os testes locais, execute `python -m unittest discover -s tests -v`. Os testes de coleta usam mocks. Para habilitar o teste real do SQL, aponte PREVISAO_TEST_POSTGRES_URL para um banco descartável chamado smart_city_test em 127.0.0.1. O teste usa uma transação revertida.
