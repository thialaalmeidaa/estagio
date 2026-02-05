import mysql.connector
import csv
import os

# Configurações de conexão com o MySQL.
# Importante: eu preciso ajustar a senha conforme meu ambiente.
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root', 
    'password': '',
    'charset': 'utf8mb4'
}

DATABASE_NAME = 'despesas_saude'

# Conecta ao servidor MySQL sem selecionar banco.
# Eu preciso disso para criar o banco de dados na primeira execução.
def conectar_mysql():
    try:
        conexao = mysql.connector.connect(**DB_CONFIG)
        return conexao
    except mysql.connector.Error as erro:
        return None

# Conecta ao banco de dados específico.
def conectar_banco(nome_banco):
    try:
        config = DB_CONFIG.copy()
        config['database'] = nome_banco
        conexao = mysql.connector.connect(**config)
        return conexao
    except mysql.connector.Error as erro:
        return None

# Cria o banco de dados se não existir.
def criar_banco_dados(conexao, nome_banco):
    try:
        cursor = conexao.cursor()
        
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {nome_banco} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        
        cursor.close()
        return True
    except mysql.connector.Error as erro:
        return False

# Cria as tabelas do sistema.
# Eu optei por usar DROP TABLE IF EXISTS para recriar do zero.
# Em produção isso seria perigoso (perda de dados), mas facilita meus testes durante o desenvolvimento.
def criar_todas_tabelas(conexao):
    try:
        cursor = conexao.cursor()
        tabelas = {
            'consolidado_despesas': """
                CREATE TABLE consolidado_despesas (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    CNPJ VARCHAR(14) NOT NULL,
                    RazaoSocial VARCHAR(255) NOT NULL,
                    Trimestre INT NOT NULL,
                    Ano INT NOT NULL,
                    ValorDespesas DECIMAL(15, 2) NOT NULL,
                    INDEX idx_cnpj (CNPJ),
                    INDEX idx_ano_trimestre (Ano, Trimestre)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            
            'despesas_agregadas': """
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
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            
            'Relatorio_cadop': """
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
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        }
        
        for nome_tabela, sql_create in tabelas.items():
            cursor.execute(f"DROP TABLE IF EXISTS {nome_tabela}")
            cursor.execute(sql_create)
        
        cursor.close()
        return True
        
    except mysql.connector.Error as erro:
        return False

# Converte valor do formato brasileiro (vírgula decimal) para float.
# Ex: "1.234,56" -> 1234.56
def converter_valor_decimal(valor_texto):
    if not valor_texto or valor_texto.strip() == '':
        return None
    
    valor_limpo = valor_texto.strip().replace(',', '.')
    
    try:
        return float(valor_limpo)
    except ValueError:
        return None

# Converte datas de diversos formatos para o padrão MySQL (YYYY-MM-DD).
def converter_data(data_texto):
    if not data_texto or data_texto.strip() == '':
        return None
    
    from datetime import datetime
    
    formatos = [
        '%Y-%m-%d',
        '%d/%m/%Y',
        '%m-%d-%Y',
        '%d-%b-%Y',
        '%d/%m/%y',
    ]
    
    for formato in formatos:
        try:
            data = datetime.strptime(data_texto.strip(), formato)
            return data.strftime('%Y-%m-%d')
        except ValueError:
            continue
    
    return None

# Remove o sufixo ".0" de strings numéricas (comum quando Pandas converte float para string).
def limpar_cnpj(valor):
    if valor is None:
        return None
    
    valor_str = str(valor).strip()
    
    if valor_str.endswith('.0'):
        valor_str = valor_str[:-2]
        
    return valor_str

# Importa o CSV para o banco usando inserção em lote (batch insert).
# Eu escolhi acumular 1000 registros e inserir de uma vez com executemany.
# Isso é muito mais rápido que fazer 1 INSERT por linha.
def importar_consolidado_despesas(conexao, caminho_arquivo):
    try:
        cursor = conexao.cursor()
        TAMANHO_LOTE = 1000
        lote_dados = []
        
        with open(caminho_arquivo, 'r', encoding='utf-8-sig') as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=';')
            
            sql_insert = """
            INSERT INTO consolidado_despesas 
            (CNPJ, RazaoSocial, Trimestre, Ano, ValorDespesas)
            VALUES (%s, %s, %s, %s, %s)
            """
            
            contador = 0
            
            for linha in leitor:
                valor_despesas = converter_valor_decimal(linha['ValorDespesas'])
                
                dados = (
                    linha['CNPJ'],
                    linha['RazaoSocial'],
                    int(linha['Trimestre']),
                    int(linha['Ano']),
                    valor_despesas
                )
                
                lote_dados.append(dados)
                contador += 1
                
                if len(lote_dados) >= TAMANHO_LOTE:
                    cursor.executemany(sql_insert, lote_dados)
                    conexao.commit()
                    lote_dados = []
            
            if lote_dados:
                cursor.executemany(sql_insert, lote_dados)
                conexao.commit()
            
        cursor.close()
        return True
        
    except Exception as erro:
        conexao.rollback()
        return False

# Importa o CSV agregado usando a mesma lógica de lotes.
def importar_despesas_agregadas(conexao, caminho_arquivo):
    try:
        cursor = conexao.cursor()
        TAMANHO_LOTE = 1000
        lote_dados = []
        
        with open(caminho_arquivo, 'r', encoding='utf-8-sig') as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=';')
            
            sql_insert = """
            INSERT INTO despesas_agregadas 
            (CNPJ, RazaoSocial, RegistroANS, Modalidade, UF, Trimestre, Ano, 
             ValorDespesas, MediaTrimestre, DesvioPadrao)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            
            contador = 0
            
            for linha in leitor:
                valor_despesas = converter_valor_decimal(linha['ValorDespesas'])
                media_trimestre = converter_valor_decimal(linha['MediaTrimestre'])
                desvio_padrao = converter_valor_decimal(linha['DesvioPadrao'])
                
                dados = (
                    limpar_cnpj(linha['CNPJ']),
                    linha['RazaoSocial'],
                    linha['RegistroANS'],
                    linha['Modalidade'],
                    linha['UF'],
                    linha['Trimestre'],
                    int(linha['Ano']),
                    valor_despesas,
                    media_trimestre,
                    desvio_padrao
                )
                
                lote_dados.append(dados)
                contador += 1
                
                if len(lote_dados) >= TAMANHO_LOTE:
                    cursor.executemany(sql_insert, lote_dados)
                    conexao.commit()
                    lote_dados = []
            
            if lote_dados:
                cursor.executemany(sql_insert, lote_dados)
                conexao.commit()
            
        cursor.close()
        return True
        
    except Exception as erro:
        conexao.rollback()
        return False

# Importa o cadastro das operadoras usando inserção em lotes.
def importar_relatorio_cadop(conexao, caminho_arquivo):
    try:
        cursor = conexao.cursor()
        TAMANHO_LOTE = 1000
        lote_dados = []
        
        with open(caminho_arquivo, 'r', encoding='utf-8') as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=';')
            
            sql_insert = """
            INSERT INTO Relatorio_cadop 
            (REGISTRO_OPERADORA, CNPJ, Razao_Social, Nome_Fantasia, Modalidade,
             Logradouro, Numero, Complemento, Bairro, Cidade, UF, CEP, DDD,
             Telefone, Fax, Endereco_eletronico, Representante, Cargo_Representante,
             Regiao_de_Comercializacao, Data_Registro_ANS)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            
            contador = 0
            
            for linha in leitor:
                dados = (
                    linha['REGISTRO_OPERADORA'] or None,
                    limpar_cnpj(linha['CNPJ']) or None,
                    linha['Razao_Social'] or None,
                    linha['Nome_Fantasia'] or None,
                    linha['Modalidade'] or None,
                    linha['Logradouro'] or None,
                    linha['Numero'] or None,
                    linha['Complemento'] or None,
                    linha['Bairro'] or None,
                    linha['Cidade'] or None,
                    linha['UF'] or None,
                    linha['CEP'] or None,
                    linha['DDD'] or None,
                    linha['Telefone'] or None,
                    linha['Fax'] or None,
                    linha['Endereco_eletronico'] or None,
                    linha['Representante'] or None,
                    linha['Cargo_Representante'] or None,
                    linha['Regiao_de_Comercializacao'] or None,
                    converter_data(linha['Data_Registro_ANS'])
                )
                
                lote_dados.append(dados)
                contador += 1
                
                if len(lote_dados) >= TAMANHO_LOTE:
                    cursor.executemany(sql_insert, lote_dados)
                    conexao.commit()
                    lote_dados = []
            
            if lote_dados:
                cursor.executemany(sql_insert, lote_dados)
                conexao.commit()
            
        cursor.close()
        return True
        
    except Exception as erro:
        conexao.rollback()
        return False

# Função principal: eu conecto, crio estruturas e importo os dados.
def main():
    conexao = conectar_mysql()
    if not conexao:
        return
    
    if not criar_banco_dados(conexao, DATABASE_NAME):
        conexao.close()
        return
    conexao.close()
    
    conexao = conectar_banco(DATABASE_NAME)
    if not conexao:
        return
    
    criar_todas_tabelas(conexao)
    
    caminho_consolidado = 'consolidado_despesas.csv'
    caminho_agregadas = 'despesas_agregadas.csv'
    caminho_cadop = os.path.join('downloads_ans', 'Relatorio_cadop.csv')
    
    importar_consolidado_despesas(conexao, caminho_consolidado)
    
    importar_despesas_agregadas(conexao, caminho_agregadas)
    
    importar_relatorio_cadop(conexao, caminho_cadop)
    
    conexao.close()

if __name__ == "__main__":
    main()