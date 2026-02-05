# Projeto de Integração com API Pública - ANS

## Visão Geral

Este projeto implementa uma solução completa para coleta, processamento e análise de dados de operadoras de planos de saúde, utilizando a API de Dados Abertos da ANS (Agência Nacional de Saúde Suplementar).

---

## 1. Integração com API Pública

### O que o código faz

O código implementa a integração com a API de Dados Abertos da ANS para baixar, processar e consolidar dados de Demonstrações Contábeis. O fluxo completo inclui:

1. **Acesso à API REST da ANS**: Identifica automaticamente os anos e trimestres disponíveis
2. **Download inteligente**: Baixa arquivos dos últimos 3 trimestres, mesmo que estejam em anos diferentes (no início do ano pode haver apenas 1 ou 2 trimestres disponíveis)
3. **Extração automática**: Todos os arquivos ZIP são baixados e extraídos
4. **Detecção de formato**: Os arquivos podem estar em CSV, TXT ou XLSX — o código identifica formato, separador e encoding automaticamente
5. **Filtro de dados**: Processa apenas registros de "Despesas com Eventos/Sinistros"
6. **Normalização e consolidação**: Une dados de diferentes estruturas em um único CSV
7. **Enriquecimento**: Faz join com dados cadastrais das operadoras e gera o arquivo final compactado

### Arquivos de saída

| Arquivo | Descrição |
|---------|-----------|
| `consolidado_despesas.csv` | Dados brutos consolidados dos 3 trimestres |
| `consolidado_despesas.zip` | Versão compactada do arquivo acima |

---

## 2. Transformação e Validação de Dados

### O que o código faz

Processa os dados consolidados realizando validações, enriquecimento e agregações estatísticas para gerar análises por operadora e UF.

### Validação de dados

| Campo | Estratégia |
|-------|------------|
| **CNPJ** | Filtragem rigorosa — registros com CNPJ inválido são removidos para garantir integridade nos joins e análises |
| **Valores monetários** | Normalização do padrão brasileiro (remove separador de milhar, converte vírgula decimal para ponto) |
| **Razão Social** | Validação simples — campo não pode ser nulo ou vazio |

### Enriquecimento de dados

- **LEFT JOIN** entre dados consolidados e cadastro de operadoras
- Registros sem correspondência são mantidos (com campos cadastrais vazios) para não perder informações financeiras
- CNPJs duplicados no cadastro: mantém apenas a primeira ocorrência

### Agregação estatística

A agregação ocorre em duas etapas para evitar distorções:

1. **Por trimestre**: Soma das despesas por operadora, UF, ano e trimestre
2. **Por operadora**: Calcula total, média, desvio padrão e quantidade de trimestres

### Arquivos de saída

| Arquivo | Descrição |
|---------|-----------|
| `despesas_agregadas.csv` | Dados agregados por operadora e UF com estatísticas |
| `Teste_thiala.zip` | Versão compactada do arquivo acima |

---

## 3. Decisões Técnicas e Trade-offs

### Processamento de arquivos: Memória vs Disco

**Estratégia escolhida**: Abordagem incremental com chunks

| Abordagem | Prós | Contras |
|-----------|------|---------|
| Tudo em memória | Código simples | Risco de estouro de RAM |
| Incremental (chunks) | Escalável, baixo uso de RAM | Código mais complexo |
| Disco (temp files) | Muito escalável | Lento, complexo |

**Justificativa**: Os arquivos variam entre 3-15 MB cada, totalizando ~50 MB consolidados. Esse volume é compatível com memória, mas implementei chunks (50k linhas) para suportar crescimento futuro sem reescrever o código.

### Detecção de formato e separador

**Estratégia**: Uso do `csv.Sniffer()` para detectar automaticamente o delimitador.

**Justificativa**: O próprio teste informa que os arquivos podem ter estruturas variadas. O Sniffer analisa uma amostra do arquivo e identifica se é vírgula, ponto-e-vírgula, tab, etc.

### Estratégia de encoding

**Estratégia**: Tentativa sequencial — UTF-8 → Latin-1 → CP1252

**Justificativa**: 
- Fixar apenas UTF-8 quebraria arquivos antigos
- Bibliotecas de detecção automática (chardet) aumentariam dependências
- Esses 3 encodings cobrem a maioria dos arquivos de órgãos públicos brasileiros

### Identificação de trimestre e ano

**Estratégia**: Extração do nome do arquivo via regex (ex: `1T2025`, `2T2024`)

**Justificativa**: A ANS segue um padrão consistente nos nomes dos arquivos.

---

## 4. Tratamento de Inconsistências

### CNPJs duplicados com Razões Sociais diferentes

**Problema**: O mesmo registro ANS aparecia com nomes ligeiramente diferentes (ex: "LTDA" vs "LTDA.")

**Solução**: Manter apenas a primeira ocorrência de cada registro

**Justificativa**: As diferenças eram pequenas e escolher uma versão "mais correta" seria arbitrário

### Valores zerados ou negativos

**Problema**: Alguns registros tinham valores zero ou negativos

**Solução**: Manter os valores originais

**Justificativa**: Podem representar situações contábeis válidas (ausência de despesas, estornos). Como o objetivo não é auditoria contábil, preservar os dados originais evita distorções.

### Registros sem correspondência no cadastro

**Problema**: Algumas despesas não encontram operadora correspondente no cadastro

**Solução**: Manter no resultado final com campos cadastrais vazios

**Justificativa**: Não perder informações financeiras que podem ser relevantes

---

## 5. Sobre o Join com Cadastro de Operadoras

O arquivo de Demonstrações Contábeis não contém CNPJ nem Razão Social — apenas o código `REG_ANS`. Para atender ao requisito de incluir essas colunas no CSV final, eu:

1. Consultei os dicionários de dados da API
2. Identifiquei a chave comum: `REGISTRO_OPERADORA` (cadastro) = `REG_ANS` (demonstrações)
3. Fiz o download do `Relatorio_cadop.csv` com dados cadastrais
4. Realizei um LEFT JOIN para trazer CNPJ e Razão Social

---

## 3. Banco de Dados e Queries SQL

Esta seção documenta as decisões técnicas relacionadas à estruturação do banco de dados MySQL e às queries analíticas desenvolvidas para responder às questões do desafio.

### 3.1 Estrutura de Tabelas (DDL)

#### Trade-off: Normalização

| Opção | Descrição | Prós | Contras |
|-------|-----------|------|---------|
| **A - Desnormalizada** | Uma tabela com todos os dados | Queries simples, menos JOINs | Redundância, maior espaço |
| **B - Normalizada** | Tabelas separadas por domínio | Sem redundância, integridade | JOINs complexos |

**Escolha: Abordagem híbrida (parcialmente desnormalizada)**

Eu criei 3 tabelas separadas por função, mas sem normalização excessiva dentro de cada uma:

```sql
-- Tabela de despesas consolidadas (granular)
CREATE TABLE consolidado_despesas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    CNPJ VARCHAR(14) NOT NULL,
    RazaoSocial VARCHAR(255) NOT NULL,
    Trimestre INT NOT NULL,
    Ano INT NOT NULL,
    ValorDespesas DECIMAL(15, 2) NOT NULL,
    INDEX idx_cnpj (CNPJ),
    INDEX idx_ano_trimestre (Ano, Trimestre)
);

-- Tabela de despesas agregadas (estatísticas)
CREATE TABLE despesas_agregadas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    CNPJ VARCHAR(14) NOT NULL,
    RazaoSocial VARCHAR(255) NOT NULL,
    RegistroANS VARCHAR(20),
    Modalidade VARCHAR(100),
    UF VARCHAR(2),
    Trimestre VARCHAR(20),
    Ano INT NOT NULL,
    ValorDespesas DECIMAL(15, 2),
    MediaTrimestre DECIMAL(15, 2),
    DesvioPadrao DECIMAL(15, 2),
    INDEX idx_cnpj (CNPJ),
    INDEX idx_registro_ans (RegistroANS)
);

-- Tabela de cadastro de operadoras
CREATE TABLE Relatorio_cadop (
    id INT AUTO_INCREMENT PRIMARY KEY,
    REGISTRO_OPERADORA VARCHAR(20),
    CNPJ VARCHAR(14),
    Razao_Social VARCHAR(255),
    Nome_Fantasia VARCHAR(255),
    Modalidade VARCHAR(100),
    Logradouro VARCHAR(255),
    Numero VARCHAR(20),
    Complemento VARCHAR(100),
    Bairro VARCHAR(100),
    Cidade VARCHAR(100),
    UF VARCHAR(2),
    CEP VARCHAR(8),
    DDD VARCHAR(3),
    Telefone VARCHAR(20),
    Fax VARCHAR(20),
    Endereco_eletronico VARCHAR(255),
    Representante VARCHAR(255),
    Cargo_Representante VARCHAR(100),
    Regiao_de_Comercializacao VARCHAR(10),
    Data_Registro_ANS DATE,
    INDEX idx_cnpj (CNPJ),
    INDEX idx_registro (REGISTRO_OPERADORA)
);
```

**Justificativa:**
- **Volume de dados**: ~2.000-5.000 registros por tabela. Esse volume não exige normalização extrema para economia de espaço
- **Frequência de atualizações**: Baixa (dados trimestrais). Não há risco de anomalias de atualização frequentes
- **Complexidade das queries**: As análises são predominantemente agregações e filtros simples. Evitar JOINs excessivos melhora a legibilidade e performance

#### Trade-off: Tipos de Dados

| Campo | Opções Consideradas | Escolha | Justificativa |
|-------|---------------------|---------|---------------|
| **Valores monetários** | DECIMAL vs FLOAT vs INTEGER (centavos) | `DECIMAL(15,2)` | Precisão exata para valores financeiros. FLOAT causaria erros de arredondamento. INTEGER em centavos exigiria conversão constante |
| **Datas** | DATE vs VARCHAR vs TIMESTAMP | `DATE` | Permite operações de data nativas (filtros, intervalos). VARCHAR perderia essa funcionalidade. TIMESTAMP é para registros de auditoria, não datas de negócio |
| **CNPJ** | VARCHAR(14) vs BIGINT | `VARCHAR(14)` | CNPJs podem ter zeros à esquerda que seriam perdidos em BIGINT |
| **UF** | VARCHAR(2) vs CHAR(2) | `VARCHAR(2)` | Diferença de performance é irrelevante para esse volume |

### 3.2 Importação de Dados (CSV → MySQL)

#### Estratégia de Importação

Eu optei por usar **Python com inserção em lotes (batch insert)** ao invés de `LOAD DATA INFILE` por alguns motivos:

| Abordagem | Prós | Contras |
|-----------|------|---------|
| LOAD DATA INFILE | Muito rápido | Menos controle sobre tratamento de erros |
| INSERT individual | Controle total | Extremamente lento |
| **Batch INSERT (executemany)** | Bom equilíbrio | Código um pouco mais complexo |

**Implementação:**
```python
TAMANHO_LOTE = 1000  # Acumulo 1000 registros por vez
cursor.executemany(sql_insert, lote_dados)
conexao.commit()
```

#### Tratamento de Inconsistências na Importação

| Tipo de Inconsistência | Tratamento | Justificativa |
|------------------------|------------|---------------|
| **Valores NULL em campos obrigatórios** | Valor padrão ou `None` | Preservo o registro para não perder informações. O campo fica vazio mas o dado financeiro é mantido |
| **Strings em campos numéricos** | Conversão com fallback para NULL | Uso `errors='coerce'` no Pandas e tratamento de exceção no Python |
| **Datas em formatos inconsistentes** | Tentativa sequencial de formatos | Implementei função que testa: `%Y-%m-%d`, `%d/%m/%Y`, `%m-%d-%Y`, `%d-%b-%Y`, `%d/%m/%y` |
| **Sufixo .0 em CNPJs** | Remoção via string | O Pandas às vezes converte números para float, adicionando `.0` |
| **Encoding incorreto** | UTF-8-sig para arquivos gerados | Garante compatibilidade com Excel e caracteres especiais |

### 3.3 Queries Analíticas

#### Query 1: Top 5 Operadoras com Maior Crescimento Percentual

**Desafio**: Operadoras podem não ter dados em todos os trimestres. Como tratar?

**Minha abordagem**: Usei `INNER JOIN` para considerar apenas operadoras presentes em AMBOS os períodos (primeiro e último trimestre).

```sql
WITH DespesasInicial AS (
    SELECT CNPJ, RazaoSocial, SUM(ValorDespesas) as ValorInicial
    FROM consolidado_despesas
    WHERE Ano = %s AND Trimestre = %s
    GROUP BY CNPJ, RazaoSocial
),
DespesasFinal AS (
    SELECT CNPJ, SUM(ValorDespesas) as ValorFinal
    FROM consolidado_despesas
    WHERE Ano = %s AND Trimestre = %s
    GROUP BY CNPJ
)
SELECT 
    i.RazaoSocial,
    i.ValorInicial,
    f.ValorFinal,
    ((f.ValorFinal - i.ValorInicial) / i.ValorInicial) * 100 as CrescimentoPercentual
FROM DespesasInicial i
INNER JOIN DespesasFinal f ON i.CNPJ = f.CNPJ
WHERE i.ValorInicial > 0
ORDER BY CrescimentoPercentual DESC
LIMIT 5
```

**Justificativa do tratamento de dados faltantes:**
- Operadoras que não existem no primeiro trimestre não "cresceram" — elas "surgiram"
- Operadoras que não existem no último trimestre podem ter encerrado operações
- O cálculo `(Final - Inicial) / Inicial` exige ambos os valores para ser matematicamente válido
- Usar `LEFT JOIN` com COALESCE(0) distorceria os resultados (crescimento infinito ou divisão por zero)

---

#### Query 2: Distribuição de Despesas por UF (Top 5)

**Desafio adicional**: Calcular também a média de despesas por operadora em cada UF.

```sql
SELECT 
    UF,
    SUM(ValorDespesas) as TotalDespesas,
    COUNT(DISTINCT CNPJ) as QtdOperadoras,
    SUM(ValorDespesas) / COUNT(DISTINCT CNPJ) as MediaPorOperadora
FROM despesas_agregadas
WHERE UF IS NOT NULL AND UF != ''
GROUP BY UF
ORDER BY TotalDespesas DESC
LIMIT 5
```

**Decisão sobre a média:**
- Eu calculei `TotalDespesas / QtdOperadoras` ao invés de `AVG(ValorDespesas)`
- **Motivo**: `AVG()` calcularia a média dos registros, não das operadoras. Se uma operadora tiver múltiplos registros, ela pesaria mais na média
- Com a divisão explícita, cada operadora contribui igualmente para a média do estado

---

#### Query 3: Operadoras Acima da Média em 2+ Trimestres

**Trade-off técnico**: Diferentes abordagens possíveis.

| Abordagem | Performance | Legibilidade | Manutenibilidade |
|-----------|-------------|--------------|------------------|
| Subqueries aninhadas | Média | Baixa | Difícil |
| **CTEs (WITH)** | Boa | Alta | Fácil |
| Window Functions | Ótima | Média | Média |
| Múltiplas queries + Python | Variável | Alta | Média |

**Minha escolha**: CTEs (Common Table Expressions)

```sql
WITH MediasTrimestrais AS (
    SELECT Ano, Trimestre, AVG(ValorDespesas) as MediaGeral
    FROM consolidado_despesas
    GROUP BY Ano, Trimestre
),
OperadorasAcima AS (
    SELECT d.CNPJ, d.RazaoSocial, d.Ano, d.Trimestre, d.ValorDespesas, m.MediaGeral
    FROM consolidado_despesas d
    INNER JOIN MediasTrimestrais m ON d.Ano = m.Ano AND d.Trimestre = m.Trimestre
    WHERE d.ValorDespesas > m.MediaGeral
)
SELECT COUNT(DISTINCT CNPJ) as TotalOperadoras
FROM (
    SELECT CNPJ
    FROM OperadorasAcima
    GROUP BY CNPJ
    HAVING COUNT(*) >= 2
) as FiltroFinal
```

**Justificativa:**
1. **Legibilidade**: CTEs separam claramente cada etapa da lógica (primeiro calcula médias, depois filtra, depois conta)
2. **Manutenibilidade**: Se precisar mudar a regra (ex: 3 trimestres ao invés de 2), basta alterar o `HAVING COUNT(*) >= 2`
3. **Performance**: O MySQL otimiza CTEs de forma eficiente para esse volume de dados
4. **Fallback**: Incluí versão alternativa com subqueries para MySQL < 8.0 (que não suporta CTEs)

---

### 3.4 Índices Criados

| Tabela | Índice | Colunas | Justificativa |
|--------|--------|---------|---------------|
| consolidado_despesas | idx_cnpj | CNPJ | JOINs e filtros por operadora |
| consolidado_despesas | idx_ano_trimestre | Ano, Trimestre | Filtros temporais nas queries analíticas |
| despesas_agregadas | idx_cnpj | CNPJ | JOINs com outras tabelas |
| despesas_agregadas | idx_registro_ans | RegistroANS | Cruzamento com cadastro |
| Relatorio_cadop | idx_cnpj | CNPJ | Buscas por operadora |
| Relatorio_cadop | idx_registro | REGISTRO_OPERADORA | JOIN com despesas |

---

## 6. Estrutura do Projeto

```
estagio/
├── config.py           # Configurações globais (URLs, pastas)
├── utils.py            # Funções auxiliares (regex, validação CNPJ)
├── downloader.py       # Download de arquivos da API
├── file_manager.py     # Leitura/escrita de arquivos
├── processor.py        # ETL (consolidação, join, agregação)
├── main.py             # Orquestrador principal
├── insert_banco.py     # Importação para MySQL
├── queries_analise.py  # Queries SQL de análise
├── downloads_ans/      # Arquivos baixados
└── dados_extraidos/    # Arquivos extraídos dos ZIPs
```

---

## 7. Como Executar

### Pré-requisitos

1. **Python 3.8+** instalado
2. **MySQL 8.0+** instalado e rodando
3. **Git** (opcional, para clonar o repositório)

### Passo 1: Instalar dependências

```bash
# Navegue até a pasta onde você extraiu/clonou o projeto
# Exemplo Windows:
cd "C:\caminho\para\o\projeto\estagio"

# Exemplo Linux/Mac:
cd /caminho/para/o/projeto/estagio

# Instale as dependências
pip install -r requirements.txt
```

> **Nota**: Substitua o caminho acima pelo local real onde o projeto está no seu computador.

Ou instale manualmente:
```bash
pip install pandas requests beautifulsoup4 validate-docbr mysql-connector-python openpyxl
```

---

### Passo 2: Configurar o MySQL

Antes de executar, configure a conexão no arquivo `insert_banco.py`:

```python
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'SUA_SENHA_AQUI',  # <- Altere aqui
    'charset': 'utf8mb4'
}
```

Certifique-se de que o MySQL está rodando:
```bash
# Windows (se instalado como serviço)
net start mysql

# Ou via XAMPP/WAMP, inicie o MySQL pelo painel
```

---

### Passo 3: Executar o pipeline completo

Um único comando executa todo o fluxo:

```bash
python main.py
```

**O que acontece (4 fases):**

| Fase | Descrição |
|------|-----------|
| 1 | Baixa os ZIPs dos últimos 3 trimestres da ANS |
| 2 | Processa e gera `consolidado_despesas.csv` e `despesas_agregadas.csv` |
| 3 | Cria o banco MySQL e importa os dados |
| 4 | Executa as 3 queries analíticas |

**Tempo estimado**: 3-7 minutos (depende da conexão)

**Saída esperada:**
```
============================================================
FASE 3: Importando dados para o MySQL...
============================================================
Importação para o banco concluída com sucesso!

============================================================
FASE 4: Executando queries analíticas...
============================================================
Queries analíticas executadas com sucesso!

============================================================
PIPELINE COMPLETO!
============================================================
```

---

### Executar scripts individualmente (opcional)

Se preferir executar cada etapa separadamente:

```bash
# Apenas baixar e processar dados (sem banco)
python main.py  # vai falhar nas fases 3/4 se MySQL não estiver configurado, mas gera os CSVs

# Apenas importar para o banco (requer CSVs já gerados)
python insert_banco.py

# Apenas executar queries (requer dados já importados)
python queries_analise.py
```

---

### Arquivos Gerados

```
estagio/
├── consolidado_despesas.csv    # Dados brutos dos 3 trimestres
├── consolidado_despesas.zip    # Versão compactada
├── despesas_agregadas.csv      # Dados agregados por operadora/UF
├── Teste_thiala.zip            # Versão compactada
├── downloads_ans/              # ZIPs baixados da ANS
└── dados_extraidos/            # Arquivos extraídos
```

---

### Solução de Problemas

| Problema | Solução |
|----------|---------|
| `ModuleNotFoundError: No module named 'pandas'` | Execute `pip install -r requirements.txt` |
| `mysql.connector.errors.InterfaceError: 2003` | Verifique se o MySQL está rodando |
| `Access denied for user 'root'` | Corrija a senha em `insert_banco.py` |
| Fases 3 e 4 falharam | O pipeline continua mesmo com erro no MySQL. Os CSVs são gerados normalmente |

Certifique-se de que o MySQL está rodando:
```bash
# Windows (se instalado como serviço)
net start mysql

# Ou via XAMPP/WAMP, inicie o MySQL pelo painel
```

---

## 8. Tecnologias Utilizadas

| Tecnologia | Uso |
|------------|-----|
| Python 3.x | Linguagem principal |
| Pandas | Manipulação de dados |
| Requests | Requisições HTTP |
| BeautifulSoup | Parsing de HTML |
| validate-docbr | Validação de CNPJ |
| MySQL | Banco de dados |
| csv.Sniffer | Detecção de delimitador |

---

## Autor

Desenvolvido como parte do processo seletivo de estágio.
