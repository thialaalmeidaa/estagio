import mysql.connector
import sys

# Configurações do banco de dados.
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'despesas_saude',
    'charset': 'utf8mb4'
}

def conectar():
    try:
        conexao = mysql.connector.connect(**DB_CONFIG)
        return conexao
    except mysql.connector.Error as erro:
        print(f"Erro ao conectar ao banco: {erro}")
        sys.exit(1)

def formatar_moeda(valor):
    if valor is None: return "R$ 0,00"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

# QUERY 1: Quais as 5 operadoras com maior crescimento percentual de despesas 
# entre o primeiro e o último trimestre analisado?
def executar_query_1(cursor):
    print("\n" + "="*70)
    print("QUERY 1: Quais as 5 operadoras com maior crescimento percentual")
    print("de despesas entre o primeiro e o último trimestre analisado?")
    print("="*70)
    
    sql_periodos = """
        SELECT Ano, Trimestre 
        FROM consolidado_despesas 
        GROUP BY Ano, Trimestre 
        ORDER BY Ano ASC, Trimestre ASC
    """
    cursor.execute(sql_periodos)
    periodos = cursor.fetchall()
    
    if len(periodos) < 2:
        print("Não há dados suficientes para calcular crescimento.")
        return

    primeiro_periodo = periodos[0]  
    ultimo_periodo = periodos[-1]   
    
    query = """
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
    """
    
    params = (primeiro_periodo[0], primeiro_periodo[1], ultimo_periodo[0], ultimo_periodo[1])
    cursor.execute(query, params)
    resultados = cursor.fetchall()

    print(f"\nPeríodo analisado: {primeiro_periodo[1]}T{primeiro_periodo[0]} → {ultimo_periodo[1]}T{ultimo_periodo[0]}")
    print("\nAs 5 operadoras com maior crescimento percentual são:\n")
    
    for i, row in enumerate(resultados, 1):
        razao, inicial, final, pct = row
        print(f"  {i}. {razao}")
        print(f"     Crescimento: {pct:.2f}%")
        print(f"     (de {formatar_moeda(inicial)} para {formatar_moeda(final)})\n")

# QUERY 2: Qual a distribuição de despesas por UF? 
# Liste os 5 estados com maiores despesas totais.
# Desafio adicional: Calcule também a média de despesas por operadora em cada UF.
def executar_query_2(cursor):
    print("\n" + "="*70)
    print("QUERY 2: Qual a distribuição de despesas por UF?")
    print("Liste os 5 estados com maiores despesas totais.")
    print("(Inclui média de despesas por operadora em cada UF)")
    print("="*70)
    
    query = """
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
    """
    
    cursor.execute(query)
    resultados = cursor.fetchall()
    
    print("\nOs 5 estados com maiores despesas totais são:\n")
    
    for i, row in enumerate(resultados, 1):
        uf, total, qtd_ops, media = row
        print(f"  {i}. {uf}")
        print(f"     Total de despesas: {formatar_moeda(total)}")
        print(f"     Quantidade de operadoras: {qtd_ops}")
        print(f"     Média por operadora: {formatar_moeda(media)}\n")

# QUERY 3: Quantas operadoras tiveram despesas acima da média geral 
# em pelo menos 2 dos 3 trimestres analisados?
def executar_query_3(cursor):
    print("\n" + "="*70)
    print("QUERY 3: Quantas operadoras tiveram despesas acima da média geral")
    print("em pelo menos 2 dos 3 trimestres analisados?")
    print("="*70)
    
    query = """
    WITH MediasTrimestrais AS (
        SELECT 
            Ano, 
            Trimestre, 
            AVG(ValorDespesas) as MediaGeral
        FROM consolidado_despesas
        GROUP BY Ano, Trimestre
    ),
    OperadorasAcima AS (
        SELECT 
            d.CNPJ,
            d.RazaoSocial,
            d.Ano,
            d.Trimestre,
            d.ValorDespesas,
            m.MediaGeral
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
    """
    
    cursor.execute(query)
    resultado = cursor.fetchone()
    total = resultado[0] if resultado else 0
    
    print(f"\nResposta: {total} operadoras tiveram despesas acima da média geral")
    print("em pelo menos 2 dos 3 trimestres analisados.")

def main():
    print("\n" + "="*70)
    print("   ANÁLISE DE DESPESAS - OPERADORAS DE PLANOS DE SAÚDE (ANS)")
    print("="*70)
    
    conexao = conectar()
    cursor = conexao.cursor()
    
    executar_query_1(cursor)
    executar_query_2(cursor)
    executar_query_3(cursor)
    
    print("\n" + "="*70)
    print("                    FIM DAS ANÁLISES")
    print("="*70 + "\n")
    
    cursor.close()
    conexao.close()

if __name__ == "__main__":
    main()
