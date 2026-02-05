import pandas as pd
import numpy as np
import os
import file_manager
import utils

# Consolida múltiplos arquivos em um único DataFrame.
# Eu usei CHUNKSIZE (leitura em blocos de 50k linhas) para evitar estouro de memória.
# Arquivos de vários MBs seriam problemáticos se eu carregasse tudo de uma vez.
def consolidar_dados(lista_arquivos):
    todos_dfs = []
    TAMANHO_CHUNK = 50000 
    
    for arquivo in lista_arquivos:
        leitura = file_manager.ler_arquivo_dados(arquivo, chunksize=TAMANHO_CHUNK)
        
        if leitura is None:
            continue
            
        nome = os.path.basename(arquivo)
        trimestre, ano = utils.identificar_trimestre(nome)
        
        # Se retornou iterador (chunks), eu processo cada bloco separadamente
        if hasattr(leitura, '__iter__') and not isinstance(leitura, pd.DataFrame):
            chunks_filtrados = []
            for i, df_chunk in enumerate(leitura):
                df_chunk_filtrado = processar_chunk(df_chunk, trimestre, ano)
                if not df_chunk_filtrado.empty:
                    chunks_filtrados.append(df_chunk_filtrado)
            
            if chunks_filtrados:
                df_arquivo_consolidado = pd.concat(chunks_filtrados, ignore_index=True)
                todos_dfs.append(df_arquivo_consolidado)
                
        else:
            df = leitura
            df_filtrado = processar_chunk(df, trimestre, ano)
            if not df_filtrado.empty:
                todos_dfs.append(df_filtrado)
    
    if todos_dfs:
        df_consolidado = pd.concat(todos_dfs, ignore_index=True)
        return df_consolidado
    else:
        return pd.DataFrame()

# Processa e normaliza cada bloco (chunk) de dados.
# Eu filtro apenas registros de "Despesas com Eventos/Sinistros" conforme pedido no requisito.
def processar_chunk(df, trimestre, ano):
    if 'DESCRICAO' in df.columns:
        df = df[df['DESCRICAO'].astype(str).str.contains('Despesas com Eventos/Sinistros', case=False, na=False)]
    else:
        return pd.DataFrame()
        
    if df.empty:
        return pd.DataFrame()
        
    df_normalizado = pd.DataFrame()
    
    # Mapeamento de colunas: eu padronizo os nomes para facilitar o processamento posterior
    colunas_para_copiar = {
        'REG_ANS': 'REG_ANS',
        'DATA': 'DATA',
        'CD_CONTA_CONTABIL': 'CD_CONTA_CONTABIL',
        'DESCRICAO': 'DESCRICAO'
    }
    
    for col_origem, col_destino in colunas_para_copiar.items():
        if col_origem in df.columns:
            df_normalizado[col_destino] = df[col_origem]
        else:
            if col_destino == 'REG_ANS': 
                df_normalizado[col_destino] = '' 
    
    df_normalizado['Trimestre'] = trimestre if trimestre else ''
    df_normalizado['Ano'] = ano if ano else ''
    
    if 'VL_SALDO_FINAL' in df.columns:
        df_normalizado['ValorDespesas'] = df['VL_SALDO_FINAL']
    else:
        df_normalizado['ValorDespesas'] = 0
        
    return df_normalizado

# Realiza o JOIN entre despesas e cadastro das operadoras.
# Eu uso o Registro ANS como chave de ligação. É similar ao PROCV do Excel.
def fazer_join(df_consolidado, df_operadoras):
    if df_consolidado is None or df_consolidado.empty:
        return None
    
    if df_operadoras is None or df_operadoras.empty:
        return df_consolidado
    
    # Remove sufixo ".0" que o Pandas adiciona em números convertidos para string
    def limpar_codigo_ans(valor):
        s = str(valor)
        if s.endswith('.0'):
            return s[:-2]
        return s.strip()
    
    df_consolidado['REG_ANS'] = df_consolidado['REG_ANS'].apply(limpar_codigo_ans)
    
    if 'REGISTRO_OPERADORA' in df_operadoras.columns:
        df_operadoras['REGISTRO_OPERADORA'] = df_operadoras['REGISTRO_OPERADORA'].apply(limpar_codigo_ans)
        
        # Eu valido os CNPJs aqui para garantir integridade dos dados
        if 'CNPJ' in df_operadoras.columns:
            qtd_antes = len(df_operadoras)
            
            df_operadoras['CNPJ_Valido'] = df_operadoras['CNPJ'].apply(utils.validar_cnpj)
            df_operadoras = df_operadoras[df_operadoras['CNPJ_Valido']]
            
            qtd_invalidos = qtd_antes - len(df_operadoras)
    else:
        return df_consolidado
    
    # Eu removo duplicatas para evitar multiplicação de linhas no join
    df_operadoras = df_operadoras.drop_duplicates(subset='REGISTRO_OPERADORA', keep='first')
    
    # LEFT JOIN: mantém todas as despesas, trazendo dados cadastrais quando disponíveis
    df_join = pd.merge(
        df_consolidado,
        df_operadoras,
        left_on='REG_ANS',
        right_on='REGISTRO_OPERADORA',
        how='left'
    )
    
    # Trata colunas duplicadas geradas pelo merge (sufixos _x, _y)
    if 'CNPJ' not in df_join.columns and 'CNPJ' in df_operadoras.columns:
         pass
         
    if 'CNPJ_y' in df_join.columns:
        df_join['CNPJ'] = df_join['CNPJ_y']
        
    if 'Razao_Social' in df_join.columns:
        df_join['RazaoSocial'] = df_join['Razao_Social']
        
    df_join['RegistroANS'] = df_join['REG_ANS']
    
    sem_match = df_join[df_join['REGISTRO_OPERADORA'].isna()]
    
    # Eu removo as colunas auxiliares e duplicadas no final
    cols_drop = ['CNPJ_x', 'CNPJ_y', 'Razao_Social', 'REGISTRO_OPERADORA', 'CNPJ_Valido']
    df_join = df_join.drop(columns=[c for c in cols_drop if c in df_join.columns])
    
    return df_join

# Calcula estatísticas agregadas por Operadora e UF.
# Inclui: soma total, média, desvio padrão e contagem.
def calcular_estatisticas(df):
    if df is None or df.empty:
        return None
    
    # Eu garanto que ValorDespesas é numérico antes de calcular
    if df['ValorDespesas'].dtype == 'object':
        df['ValorDespesas'] = df['ValorDespesas'].astype(str).str.replace('.', '', regex=False).str.replace(',', '.', regex=False)
        
    df['ValorDespesas'] = pd.to_numeric(df['ValorDespesas'], errors='coerce').fillna(0)
    
    estatisticas = df.groupby(['RazaoSocial', 'UF'])['ValorDespesas'].agg(
        TotalDespesas='sum',
        MediaTrimestre='mean',
        DesvioPadrao='std',
        QtdRegistros='count'
    ).reset_index()
    
    estatisticas['DesvioPadrao'] = estatisticas['DesvioPadrao'].fillna(0)
    estatisticas = estatisticas.sort_values('TotalDespesas', ascending=False)
    
    return estatisticas
