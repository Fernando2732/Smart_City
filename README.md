# Cidade Inteligente: ETL de dados climáticos

Projeto da disciplina de Engenharia de Dados e Big Data que implementa, em Python e com orientação a objetos, o fluxo obrigatório:

```text
API Open-Meteo
      ↓
MongoDB Atlas (dados brutos)
      ↓
Transformação com pandas
      ↓
NeonDB/PostgreSQL (dados tratados)
      ↓
Dashboard Streamlit
```

Os dados da API são gravados primeiro no Atlas. O pipeline recupera exatamente o documento recém-gravado, transforma sua série horária e só então carrega o resultado no NeonDB.

## Organização

- `src/config.py`: carrega o `.env` e centraliza as conexões;
- `src/extract.py`: consulta a Open-Meteo e recupera dados brutos do Atlas;
- `src/transform.py`: converte o JSON bruto em um `DataFrame` limpo e tipado;
- `src/load.py`: carrega dados brutos no Atlas e dados tratados no NeonDB;
- `orchestration_prefect.py`: define as quatro tasks e o flow sequencial do Prefect;
- `run_etl.py`: ponto de entrada que chama o flow;
- `dashboard/app.py` e `dashboard/nothing_theme.py`: dashboard web inspirado no Nothing Weather, lendo os dados tratados do NeonDB;
- `servidor.py`: expõe os dados tratados no Neon como ferramentas MCP;
- `src/banco.py` e `src/assistente.py`: implementam as consultas ao Neon e a integração com o modelo;
- `cliente_teste.py`: conecta ao servidor MCP pelo terminal para testar as ferramentas.

As cidades cadastradas incluem Pernambuco (`recife`, `olinda`, `jaboatao_dos_guararapes`, `caruaru`, `petrolina` e `garanhuns`) além das capitais `sao_paulo`, `rio_de_janeiro` e `brasilia`. O período padrão vai de 1 a 7 de janeiro de 2024, com 168 medições horárias por cidade.

## Requisitos

- Python 3.10 ou superior;
- cluster e usuário configurados no MongoDB Atlas;
- projeto e banco PostgreSQL configurados no Neon;
- acesso à internet.

## Instalação

Execute os comandos abaixo na raiz do projeto.

Para criar e ativar o ambiente (somente se ainda não tiver um):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Se já tiver `.venv`, pule a criação e apenas ative o ambiente. Se usa `env`, ative `env\Scripts\Activate.ps1`. Com o ambiente ativo, execute `python -m pip install -r requirements.txt` para instalar também o Streamlit.

## Variáveis de ambiente

Crie ou complete o arquivo `.env` na raiz de `Smart_City`, usando `.env.example` como referência.

```env
MONGODB_URI=mongodb+srv://USUARIO:SENHA@SEU_CLUSTER.mongodb.net/?retryWrites=true&w=majority
NEON_DATABASE_URL=postgresql://USUARIO:SENHA@SEU_ENDPOINT.neon.tech/neondb?sslmode=require&channel_binding=require
```

`DATABASE_URL` também é aceita quando `NEON_DATABASE_URL` não está definida. A configuração é carregada uma única vez por processo e compartilhada pelo pipeline e pelo dashboard.

### MongoDB Atlas

No Atlas, use **Connect → Drivers → Python**, copie a URI e substitua a senha. O IP da máquina deve estar liberado em **Network Access**.

### NeonDB

1. Crie uma conta e um projeto em <https://console.neon.tech/>.
2. No painel do projeto, clique em **Connect**.
3. Selecione a branch, o banco e o usuário desejados.
4. Escolha **Python** ou apenas copie a **Connection string**.
5. Cole a URI completa em `NEON_DATABASE_URL`.

Não versionar o `.env`: ele contém as senhas dos dois bancos. Arquivos terminados em `.env` também estão ignorados pelo Git.

## Execução

Com o ambiente ativo e as credenciais configuradas, rode o pipeline:

```powershell
# Carga padrão (Recife)
python run_etl.py

# Carga completa das 6 cidades de Pernambuco
python run_etl.py --pernambuco --inicio 2024-01-01 --fim 2024-01-07

# Cidades específicas
python run_etl.py --cidades recife caruaru petrolina --inicio 2024-01-01 --fim 2024-01-07

# Agendamento recorrente com Prefect (cron diário às 06:00)
python run_etl.py --pernambuco --agendar --cron "0 6 * * *"
```

O console demonstra explicitamente as quatro etapas:

```text
1/4 - Extraindo dados da API...
2/4 - Armazenando dados brutos no MongoDB Atlas...
3/4 - Recuperando do Atlas e transformando...
4/4 - Armazenando dados transformados no NeonDB...
```

O flow `ETL Clima Open-Meteo` chama as tasks diretamente, uma por vez:

- `extract`: consulta a API com `Extract.clima()`;
- `load_data`: grava o JSON bruto com `Load.load_mongo()` e retorna seu `ObjectId`;
- `transform`: recupera esse documento do Atlas e chama `Transform.transform_clima()`;
- `load_neon`: envia o `DataFrame` para `Load.load_neon()`, mantendo a tabela `historico_clima`.

Cada task só inicia após a anterior terminar com sucesso. Falhas são propagadas ao flow e impedem as próximas etapas. As conexões MongoDB de cada task são fechadas em `finally`; a conexão PostgreSQL continua sendo gerenciada pelo método de carga existente.

A extração e a carga no Neon têm até três retries, com intervalo de dez segundos. A carga no Neon usa o `upsert` existente. A escrita no MongoDB e o flow completo têm retries desativados, pois repetir `insert_one` criaria outro documento bruto. Novas execuções manuais continuam adicionando um documento no Atlas, conforme o comportamento original. A persistência de resultados das tasks está desativada para que cada execução processe seus próprios dados.

O Prefect registra estados e logs das tasks e do flow. A execução local não exige agendamentos, deployments, workers ou Prefect Cloud.

Para validar localmente, sem consultar a API nem escrever nos bancos:

```powershell
python -m unittest discover -s tests -v
```

Os testes de orquestração usam o Prefect real com API, MongoDB e Neon substituídos por mocks. A validação de ponta a ponta depende das credenciais no `.env` e de acesso aos serviços.

## Bancos gerados

No MongoDB Atlas, cada execução adiciona o JSON bruto em:

- banco: `cidade_inteligente`;
- coleção: `clima_recife`.

O documento recebe `data_extracao` em UTC. Novas execuções acrescentam documentos, sem apagar o histórico. Documentos antigos continuam preservados, mesmo que ainda não tenham esse campo.

No NeonDB, o método cria automaticamente a tabela `historico_clima` com:

| Coluna | Tipo | Descrição |
| --- | --- | --- |
| `id` | `BIGSERIAL` | chave primária |
| `cidade` | `VARCHAR(100)` | cidade consultada |
| `data_hora` | `TIMESTAMP` | data e hora da medição |
| `temperatura` | `DOUBLE PRECISION` | temperatura em °C |
| `umidade` | `DOUBLE PRECISION` | umidade relativa em % |
| `chuva` | `DOUBLE PRECISION` | precipitação em mm |

A combinação `cidade + data_hora` é única. Se o pipeline for executado novamente para o mesmo período, os valores são atualizados por `upsert`, sem duplicar as medições no Neon.

Para conferir no **SQL Editor** do Neon:

```sql
SELECT COUNT(*) FROM historico_clima;

SELECT *
FROM historico_clima
ORDER BY data_hora
LIMIT 10;
```

## Tratamento dos dados

`Transform.transform_clima()` renomeia as colunas da API para `data_hora`, `temperatura`, `umidade` e `chuva` e converte data/hora e números para seus tipos apropriados. Todas as medições de `hourly` são mantidas.

Valores `null` no JSON são recebidos como `None` no Python, preservados como ausências no pandas e enviados como `NULL` ao Neon. A chuva ausente não é mais substituída por `0.0`; o zero informado pela fonte continua sendo zero. A mesma preservação vale para temperatura e umidade. A ocorrência de ausências na carga real deve ser conferida nas consultas abaixo; os testes incluem esse caso explicitamente.

Para corrigir possíveis zeros artificiais de uma execução anterior, execute novamente `python run_etl.py` para o período de exemplo. O `upsert` atualiza essas medições no Neon. Outros períodos já carregados precisam ser reprocessados com os respectivos parâmetros do flow; não é possível distinguir um zero artificial de um zero real apenas pela tabela final.

## Adequações da Aula 08

- **Configuração:** as leituras de credenciais e o `load_dotenv()` ficam somente em `src/config.py`.
- **Dados completos:** o Transform recebe um documento com listas de medições horárias e converte todas elas, sem selecionar apenas o primeiro resultado. O flow confere a quantidade de horários no bronze e de linhas transformadas. Metadados da resposta, como coordenadas e unidades, continuam disponíveis no bronze; a tabela final mantém as três variáveis climáticas solicitadas pelo projeto.
- **Valores ausentes:** são preservados como nulos, inclusive na chuva.
- **Carga recente:** o projeto já passa o ID retornado por `insert_one` para a transformação. Essa leitura recupera exatamente a carga da própria execução, mesmo que outra execução grave dados depois. Por isso, foi mantida em vez de acrescentar uma busca global pela maior data. O método de leitura da coleção completa continua disponível para consultar o histórico.
- **Dashboard:** consulta somente a tabela tratada no Neon, com a conexão do `config.py`. Não chama a API nem consulta o MongoDB.
  
imagem do dashboard
<img width="886" height="884" alt="image" src="https://github.com/user-attachments/assets/1e4563a3-4478-412d-b0e0-5a0a301e7fb5" />

## Conferência da carga

Depois de rodar o pipeline, confira as quantidades nos logs. Para Recife, de 01/01/2024 a 07/01/2024, são esperadas 168 medições no documento bruto, na transformação e no Neon para esse mesmo recorte. Um documento no Mongo contém vários horários; não compare a quantidade de documentos com a quantidade de linhas SQL.

No shell do MongoDB conectado ao Atlas, consulte a carga mais recente de Recife:

```javascript
use cidade_inteligente
const carga = db.clima_recife.findOne({}, {}, {sort: {data_extracao: -1}})
carga.data_extracao
carga.hourly.time.length
carga.hourly.rain.filter(valor => valor === null).length
```

Se a coleção estiver vazia, rode o pipeline antes dessas consultas. Confira também `temperature_2m` e `relative_humidity_2m` no documento. Para visualizar as datas do histórico:

```javascript
db.clima_recife.find({}, {data_extracao: 1}).sort({data_extracao: -1})
```

No SQL Editor do Neon, confira o mesmo período:

```sql
SELECT COUNT(*) AS medicoes,
       COUNT(*) FILTER (WHERE temperatura IS NULL) AS temperatura_ausente,
       COUNT(*) FILTER (WHERE umidade IS NULL) AS umidade_ausente,
       COUNT(*) FILTER (WHERE chuva IS NULL) AS chuva_ausente
FROM historico_clima
WHERE cidade = 'recife'
  AND data_hora >= '2024-01-01'
  AND data_hora < '2024-01-08';
```

As contagens de ausências devem corresponder às do documento bruto usado nessa execução. Se executar outra cidade ou período, ajuste a coleção e o filtro SQL. Repetir a mesma carga mantém 168 linhas nesse recorte do Neon e acrescenta um documento ao histórico do Atlas.

## Dashboard e entrega

Após concluir a carga, execute na raiz de `Smart_City`:

```powershell
python -m streamlit run dashboard/app.py
```

Abra o endereço local mostrado no terminal. O dashboard web segue uma identidade visual inspirada no **Nothing Weather** (modo escuro minimalista, tipografia dot-matrix, ícones vetoriais em matriz de pontos e destaques em vermelho) e lê exclusivamente do NeonDB:

- seleção entre todas as cidades carregadas no Neon (incluindo as cidades de Pernambuco) e filtro por intervalo de datas;
- card principal com temperatura, sensação térmica estimada, condição climática em matriz de pontos e barra dinâmica de alertas;
- métricas circulares (máxima/mínima, umidade média, chuva acumulada, status, horas com chuva, amplitude térmica e pico de chuva);
- faixas de últimas 12 horas e resumo diário;
- gráficos interativos de temperatura, umidade e precipitação;
- comparativo visual entre todas as cidades carregadas no mesmo período;
- tabela filtrada com botão para baixar os dados em CSV e botão para atualizar o cache.

As consultas ficam em cache por até 10 minutos. Se rodar o pipeline novamente e quiser ver imediatamente a atualização, interrompa o Streamlit com `Ctrl+C` e execute o comando novamente. Quando todas as temperaturas do período forem ausentes, o indicador mostra `Sem dados`.

## Aula 10 — Servidor MCP

O servidor usa a mesma `NEON_DATABASE_URL` do ETL e do dashboard. Instale as dependências atualizadas com `python -m pip install -r requirements.txt` no ambiente virtual ativo.

As ferramentas de consulta ao Neon funcionam com a conexão já configurada. Para fazer perguntas em português com `perguntar_ao_banco`, acrescente estas variáveis ao `.env`:

```env
GPT=
MODELO=gpt-6-luna
OPENAI_BASE_URL=
```

Preencha `GPT` com sua chave de API. `OPENAI_API_KEY` também é aceita. `MODELO` usa `gpt-6-luna` por padrão quando omitida ou vazia. Com outro provedor compatível com a API OpenAI, preencha `OPENAI_BASE_URL` com a URL base indicada por ele e use em `MODELO` o identificador de um modelo disponível nesse serviço. Ao responder uma pergunta, o servidor envia ao provedor o esquema das tabelas e as linhas retornadas pela consulta.

| Ferramenta | Resultado |
| --- | --- |
| `listar_tabelas()` | Nomes das tabelas no schema `public`. |
| `descrever_tabela(tabela)` | Nomes e tipos das colunas da tabela. |
| `contar_linhas(tabela)` | Total de linhas da tabela, como inteiro. Passe o nome simples, por exemplo `historico_clima`. |
| `executar_select(sql)` | Até 10 linhas de um único `SELECT`, com suporte a `WITH`. |
| `perguntar_ao_banco(pergunta)` | SQL gerado, até 10 linhas e uma resposta em português. |

`BancoComLimite` herda de `BancoNeon` e limita a 10 linhas o retorno de `consultar`. As consultas usam transações de somente leitura. O limite não altera o resultado de agregações como `COUNT(*)` e `AVG(temperatura)`.

Para listar as ferramentas, mostrar as tabelas e contar as linhas de `historico_clima`, execute na raiz do projeto:

```powershell
python cliente_teste.py
```

Com uma chave configurada, teste a pergunta “Qual é a temperatura média registrada por cidade?”. O cliente mostra o SQL gerado e a resposta.

Para conectar um cliente MCP, configure como comando o executável Python do ambiente virtual e passe o caminho absoluto de `servidor.py` como argumento. O processo usa o transporte `stdio`. Para testar interativamente com o MCP Inspector, com Node.js e `npx` disponíveis, execute:

```powershell
fastmcp dev inspector servidor.py
```

No Inspector, use `contar_linhas` com `historico_clima` e `executar_select` com `SELECT * FROM public.historico_clima ORDER BY id`.

## Critérios atendidos

- API pública relacionada a Smart Cities;
- código Python organizado nas classes `Extract`, `Transform` e `Load`;
- dados brutos persistidos no banco NoSQL MongoDB Atlas;
- leitura do documento diretamente do Atlas antes da transformação;
- transformação com pandas;
- dados tratados persistidos no banco relacional PostgreSQL do NeonDB;
- conexões protegidas por variáveis de ambiente;
- carga relacional repetível sem duplicação;
- orquestração sequencial com tasks, flow, logs e retries do Prefect;
- identificação de cada carga bruta com `data_extracao` e preservação de valores ausentes;
- dashboard Streamlit conectado ao Neon.

## Integrantes

- [GabrielHen-dev](https://github.com/GabrielHen-dev)
- [dgcavalcante](https://github.com/dgcavalcante)
- [lucaschavessf](https://github.com/lucaschavessf)
- [allyssonifx](https://github.com/allyssonifx)
- [Fernando2732](https://github.com/Fernando2732)
- [MatheusAS1](https://github.com/MatheusAS1)
- [Carlos Henrique](https://github.com/Carlos-HenriqueDev)
- [Allana Gadêlha](https://github.com/Allana-Gadelha)

## Referências

- [Open-Meteo](https://open-meteo.com/)
- [MongoDB PyMongo](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/)
- [Neon Docs](https://neon.com/docs/)
- [Psycopg](https://www.psycopg.org/psycopg3/docs/)
- [Pandas](https://pandas.pydata.org/docs/)
- [Prefect: tasks](https://docs.prefect.io/v3/concepts/tasks)
- [Prefect: retries](https://docs.prefect.io/v3/how-to-guides/workflows/retries)
- [FastMCP: comandos de execução e inspeção](https://gofastmcp.com/docs/cli/overview)
