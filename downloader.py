import requests
import re
from bs4 import BeautifulSoup
import os
import config
import utils

# Faz requisição GET e retorna o HTML da página.
# Equivale a acessar a URL no navegador e obter o código-fonte.
def obter_html_pagina(url):
    try:
        resposta = requests.get(url)
        if resposta.status_code == 200:
            return resposta.text
        else:
            return None
    except Exception as e:
        return None

# Analisa o HTML e extrai links que correspondem a anos (ex: "2024/").
# Eu precisei fazer isso porque o site da ANS organiza os dados em pastas por ano.
def encontrar_links_anos(html):
    soup = BeautifulSoup(html, 'html.parser')
    anos_encontrados = []
    
    for link in soup.find_all('a'):
        href = link.get('href')
        
        if href:
            match = re.match(r'^(\d{4})/?$', href)
            
            if match:
                ano = int(match.group(1))
                url_completa = config.URL_BASE + "/" + str(ano) + "/"
                anos_encontrados.append((ano, url_completa))
    
    return anos_encontrados

# Entra na página de um ano e localiza todos os arquivos .zip disponíveis.
# Eu também identifico o trimestre pelo nome do arquivo.
# Tive que tratar URLs absolutas e relativas porque o site não segue um padrão único.
def encontrar_arquivos_zip(html, url_base_ano, ano):
    soup = BeautifulSoup(html, 'html.parser')
    arquivos_zip = []
    
    for link in soup.find_all('a'):
        href = link.get('href')
        
        if href and href.endswith('.zip'):
            if href.startswith('http'):
                url_zip = href
            else:
                if href.startswith('/'):
                    href = href[1:]
                url_zip = url_base_ano + href
            
            nome_arquivo = href.split('/')[-1]
            match_trimestre = re.search(r'(\d)T', nome_arquivo)
            
            if match_trimestre:
                trimestre = int(match_trimestre.group(1))
            else:
                trimestre = 0
            
            info_zip = {
                'url': url_zip,
                'nome': nome_arquivo,
                'trimestre': trimestre,
                'ano': ano
            }
            
            arquivos_zip.append(info_zip)
    
    return arquivos_zip

# Baixa o arquivo da URL e salva na pasta de destino.
# Eu usei stream=True para processar em blocos (chunks) e evitar consumo excessivo de memória.
def baixar_arquivo(url, pasta_destino):
    nome_arquivo = url.split('/')[-1]
    caminho_arquivo = os.path.join(pasta_destino, nome_arquivo)
    
    try:
        resposta = requests.get(url, stream=True)
        if resposta.status_code == 200:
            with open(caminho_arquivo, 'wb') as arquivo:
                for chunk in resposta.iter_content(chunk_size=8192):
                    arquivo.write(chunk)
            
            return caminho_arquivo
        else:
            return None
    except Exception as e:
        return None

# Função principal de download: busca os anos, identifica os ZIPs e baixa os 3 trimestres mais recentes.
# Eu decidi interromper a busca assim que atingir a meta de 3 arquivos para economizar tempo.
def baixar_ultimos_3_trimestres(lista_anos_ordenada):
    zips_para_baixar = []
    zips_faltando = 3
    
    for ano, url_ano in lista_anos_ordenada:
        if zips_faltando <= 0:
            break
        
        html_ano = obter_html_pagina(url_ano)
        if not html_ano:
            continue
        
        zips_do_ano = encontrar_arquivos_zip(html_ano, url_ano, ano)
        if not zips_do_ano:
            continue
        
        zips_ordenados = utils.ordenar_zips_por_trimestre(zips_do_ano)
        
        zips_para_pegar = zips_ordenados[:zips_faltando]
        
        for zip_info in zips_para_pegar:
            zips_para_baixar.append(zip_info)
        
        zips_faltando = zips_faltando - len(zips_para_pegar)
    
    arquivos_baixados = []
    for zip_info in zips_para_baixar:
        caminho = baixar_arquivo(zip_info['url'], config.PASTA_DOWNLOADS)
        if caminho:
            arquivos_baixados.append(caminho)
    
    return arquivos_baixados

# Baixa o arquivo de cadastro das operadoras (dados complementares como endereço e telefone).
# Eu criei uma função separada porque está em uma página diferente.
def baixar_dados_operadoras():
    html = obter_html_pagina(config.URL_OPERADORAS)
    if not html:
        return None
    
    soup = BeautifulSoup(html, 'html.parser')
    arquivo_csv = None
    
    for link in soup.find_all('a'):
        href = link.get('href')
        if href and href.endswith('.csv'):
            if href.startswith('http'):
                arquivo_csv = href
            else:
                arquivo_csv = config.URL_OPERADORAS + href
            break
    
    if not arquivo_csv:
        return None
    
    # Eu fiz o import aqui dentro para evitar dependência circular entre módulos
    from file_manager import ler_arquivo_dados
    
    caminho = baixar_arquivo(arquivo_csv, config.PASTA_DOWNLOADS)
    if caminho:
        df = ler_arquivo_dados(caminho)
        return df
    
    return None
