import re
from validate_docbr import CNPJ

# Extrai o trimestre e o ano do nome do arquivo usando regex.
# Ex: "1T2024.zip" retorna (1, 2024).
# Eu preciso disso para ordenar os dados cronologicamente.
def identificar_trimestre(nome_arquivo):
    match = re.search(r'(\d)T(\d{4})', nome_arquivo)
    
    if match:
        trimestre = int(match.group(1))
        ano = int(match.group(2))
        return (trimestre, ano)
    
    return (None, None)

# Função auxiliar para pegar o ano da tupla, uso ela na ordenação.
def _obter_ano(tupla_ano):
    return tupla_ano[0]

# Ordena a lista de anos do mais recente para o mais antigo.
# Eu fiz assim para garantir que vou processar os dados mais novos primeiro.
def ordenar_anos_por_recente(lista_anos):
    if not lista_anos:
        return []
    
    lista_ordenada = sorted(lista_anos, key=_obter_ano, reverse=True)
    
    return lista_ordenada

# Auxiliar para ordenar os ZIPs: primeiro pelo ano, depois pelo trimestre.
def _obter_chave_ordenacao_zip(zip_info):
    return (zip_info['ano'], zip_info['trimestre'])

# Ordena os arquivos ZIP dentro de cada ano.
# Eu priorizo trimestres mais recentes (ex: 4º tri antes do 1º tri).
def ordenar_zips_por_trimestre(lista_zips):
    lista_ordenada = sorted(
        lista_zips,
        key=_obter_chave_ordenacao_zip,
        reverse=True
    )
    return lista_ordenada

# Remove caracteres não numéricos do CNPJ (ponto, traço, barra).
# Eu optei por armazenar apenas números no banco porque é mais eficiente para buscas.
def limpar_cnpj(cnpj):
    return re.sub(r'\D', '', str(cnpj))

# Valida se o CNPJ é real usando a biblioteca validate_docbr (verifica dígitos verificadores).
# Eu achei importante incluir isso para manter a integridade dos dados.
def validar_cnpj(cnpj):
    cnpj_limpo = limpar_cnpj(cnpj)
    
    validador = CNPJ()
    return validador.validate(cnpj_limpo)
