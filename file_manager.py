import os
import zipfile
import pandas as pd
import csv
import config

# Cria os diretórios de trabalho se não existirem.
# Eu faço isso no início para evitar erros ao tentar salvar arquivos em pastas inexistentes.
def criar_pastas():
    if not os.path.exists(config.PASTA_DOWNLOADS):
        os.makedirs(config.PASTA_DOWNLOADS)
    
    if not os.path.exists(config.PASTA_EXTRAIDOS):
        os.makedirs(config.PASTA_EXTRAIDOS)

# Extrai o conteúdo do arquivo ZIP para a pasta de destino.
def extrair_zip(caminho_zip, pasta_destino):
    nome_zip = os.path.basename(caminho_zip)
    
    arquivos_extraidos = []
    
    try:
        with zipfile.ZipFile(caminho_zip, 'r') as zip_ref:
            lista_arquivos = zip_ref.namelist()
            zip_ref.extractall(pasta_destino)
            
            for arquivo in lista_arquivos:
                caminho_completo = os.path.join(pasta_destino, arquivo)
                arquivos_extraidos.append(caminho_completo)
        
        return arquivos_extraidos
    
    except Exception as e:
        return []

# Percorre recursivamente a pasta e retorna todos os arquivos de dados encontrados.
# Eu decidi suportar múltiplas extensões: .csv, .txt e .xlsx
def encontrar_arquivos_dados(pasta):
    extensoes_validas = ['.csv', '.txt', '.xlsx']
    arquivos_encontrados = []
    
    for raiz, pastas, arquivos in os.walk(pasta):
        for arquivo in arquivos:
            extensao = os.path.splitext(arquivo)[1].lower()
            
            if extensao in extensoes_validas:
                caminho_completo = os.path.join(raiz, arquivo)
                arquivos_encontrados.append(caminho_completo)
    
    return arquivos_encontrados

# Lê o arquivo e converte para DataFrame do Pandas.
# Eu usei csv.Sniffer para detectar automaticamente o delimitador (vírgula ou ponto-e-vírgula).
# Escolhi essa abordagem porque os arquivos CSV no Brasil variam muito de formato.
def ler_arquivo_dados(caminho_arquivo, chunksize=None):
    extensao = os.path.splitext(caminho_arquivo)[1].lower()
    nome_arquivo = os.path.basename(caminho_arquivo)
    
    try:
        if extensao == '.xlsx':
            return pd.read_excel(caminho_arquivo)
        
        elif extensao in ['.csv', '.txt']:
            separador = None
            encoding_usado = 'utf-8'
            
            # Eu tento múltiplos encodings porque arquivos brasileiros usam latin-1 ou cp1252 frequentemente
            encodings_para_tentar = ['utf-8', 'latin-1', 'cp1252']
            
            for enc in encodings_para_tentar:
                try:
                    with open(caminho_arquivo, 'r', encoding=enc, errors='ignore') as f:
                        amostra = f.read(4096)
                        
                        amostra = "\n".join([line for line in amostra.splitlines() if line.strip()])
                        
                        try:
                            dialect = csv.Sniffer().sniff(amostra, delimiters=';,\t|')
                            separador = dialect.delimiter
                            encoding_usado = enc
                            break
                        except csv.Error:
                            continue
                except:
                    continue
            
            # Se não conseguir detectar, uso ponto-e-vírgula que é o padrão mais comum no Brasil
            if not separador:
                 separador = ';'
            
            try:
                # Se chunksize for informado, retorna um iterador para leitura em blocos.
                # Eu fiz isso para conseguir processar arquivos maiores que a memória disponível.
                iterador_ou_df = pd.read_csv(
                    caminho_arquivo, 
                    sep=separador, 
                    encoding=encoding_usado, 
                    chunksize=chunksize,
                    on_bad_lines='skip'
                )
                
                if chunksize:
                    return iterador_ou_df
                else:
                    return iterador_ou_df
                    
            except Exception as e:
                return None
        
        else:
            return None
    
    except Exception as e:
        return None

# Salva o DataFrame em CSV e compacta em ZIP.
# Eu uso utf-8-sig para compatibilidade com Excel (exibe acentos corretamente).
def salvar_csv_e_zip(df, nome_csv, nome_zip):
    df.to_csv(nome_csv, index=False, sep=';', encoding='utf-8-sig')
    
    with zipfile.ZipFile(nome_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
        zipf.write(nome_csv, os.path.basename(nome_csv))
