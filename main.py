import pandas as pd
import config
import utils
import file_manager
import downloader
import processor

# Função principal que orquestra todo o fluxo de execução.
# Eu organizo as chamadas na sequência correta para garantir que tudo funcione.
def main():
    # 1. Eu preparo a estrutura de diretórios primeiro
    file_manager.criar_pastas()
    
    # 2. Acesso o site da ANS e identifico os anos disponíveis
    html_principal = downloader.obter_html_pagina(config.URL_BASE)
    if not html_principal:
        return
    
    lista_anos = downloader.encontrar_links_anos(html_principal)
    if not lista_anos:
        return
    
    # 3. Baixo os arquivos ZIP dos 3 últimos trimestres
    lista_anos_ordenada = utils.ordenar_anos_por_recente(lista_anos)
    arquivos_baixados = downloader.baixar_ultimos_3_trimestres(lista_anos_ordenada)
    
    if not arquivos_baixados:
        return
    
    # 4. Extraio os arquivos compactados
    for arquivo_zip in arquivos_baixados:
        file_manager.extrair_zip(arquivo_zip, config.PASTA_EXTRAIDOS)
    
    # 5. Localizo todos os arquivos de dados extraídos
    arquivos_dados = file_manager.encontrar_arquivos_dados(config.PASTA_EXTRAIDOS)
    if not arquivos_dados:
        return
    
    # 6. Consolido os dados em um único DataFrame (processando com chunks)
    df_consolidado = processor.consolidar_dados(arquivos_dados)
    if df_consolidado.empty:
        return
    
    # 7. Baixo o cadastro das operadoras para enriquecimento
    df_operadoras = downloader.baixar_dados_operadoras()
    
    # 8. Realizo o JOIN entre despesas e cadastro
    if df_operadoras is not None:
        df_completo = processor.fazer_join(df_consolidado, df_operadoras)
    else:
        df_completo = df_consolidado
    
    # 9. Seleciono as colunas desejadas para exportação
    colunas_desejadas = ['CNPJ', 'RazaoSocial', 'Trimestre', 'Ano', 'ValorDespesas']
    colunas_existentes = [col for col in colunas_desejadas if col in df_completo.columns]
    
    if 'CNPJ' in df_completo.columns:
        df_completo['CNPJ'] = df_completo['CNPJ'].astype(str).replace(r'\.0$', '', regex=True)
    
    df_final = df_completo[colunas_existentes]
    
    # Gero o primeiro arquivo de saída (consolidado bruto)
    file_manager.salvar_csv_e_zip(df_final, "consolidado_despesas.csv", "consolidado_despesas.zip")
    
    # ==========================================================
    # SEGUNDA FASE: Geração do arquivo agregado (Teste_thiala)
    # ==========================================================
    
    df_validado = df_completo.copy()
    
    # Eu removo registros sem Razão Social
    df_validado = df_validado[df_validado['RazaoSocial'].notna() & (df_validado['RazaoSocial'] != '')]
    
    # Converto valores monetários (formato BR usa vírgula como decimal)
    df_validado['ValorDespesas'] = df_validado['ValorDespesas'].astype(str).str.replace('.', '', regex=False).str.replace(',', '.', regex=False)
    df_validado['ValorDespesas'] = pd.to_numeric(df_validado['ValorDespesas'], errors='coerce').fillna(0)
    df_validado = df_validado[df_validado['ValorDespesas'] > 0]
    
    # Eu valido os CNPJs para garantir qualidade dos dados
    if 'CNPJ' in df_validado.columns:
        df_validado = df_validado[df_validado['CNPJ'].notna()]
        df_validado['CNPJ_Limpo'] = df_validado['CNPJ'].astype(str).str.replace(r'\D', '', regex=True)
        df_validado = df_validado[df_validado['CNPJ_Limpo'].str.len() >= 14]
        df_validado = df_validado.drop(columns=['CNPJ_Limpo'])
    
    cols_extras = ['CNPJ', 'RegistroANS', 'Modalidade', 'Ano']
    for col in cols_extras:
        if col not in df_validado.columns:
            df_validado[col] = ''
    
    # Primeira agregação: por trimestre
    cols_quebra_trimestre = ['RazaoSocial', 'UF', 'Ano', 'Trimestre']
    df_trimestre = df_validado.groupby(cols_quebra_trimestre, as_index=False).agg(
        ValorTrimestre=('ValorDespesas', 'sum'),
        CNPJ=('CNPJ', 'first'),
        RegistroANS=('RegistroANS', 'first'),
        Modalidade=('Modalidade', 'first')
    )
    
    # Segunda agregação: por operadora (com média e desvio padrão)
    cols_chaves = ['RazaoSocial', 'UF']
    df_final_thiala = df_trimestre.groupby(cols_chaves, as_index=False).agg(
        ValorDespesas=('ValorTrimestre', 'sum'),
        MediaTrimestre=('ValorTrimestre', 'mean'),
        DesvioPadrao=('ValorTrimestre', 'std'),
        Qtd_Trimestres=('ValorTrimestre', 'count'),
        CNPJ=('CNPJ', 'first'),
        RegistroANS=('RegistroANS', 'first'),
        Modalidade=('Modalidade', 'first'),
        Ano=('Ano', 'max')
    )
    
    df_final_thiala['Trimestre'] = 'Agregado'
    df_final_thiala['DesvioPadrao'] = df_final_thiala['DesvioPadrao'].fillna(0)
    
    cols_exportacao = [
        'CNPJ', 'RazaoSocial', 'RegistroANS', 'Modalidade', 'UF', 
        'Trimestre', 'Ano', 
        'ValorDespesas',
        'MediaTrimestre', 
        'DesvioPadrao'
    ]
    
    df_final_thiala = df_final_thiala.sort_values(by='ValorDespesas', ascending=False)
    cols_existentes = [c for c in cols_exportacao if c in df_final_thiala.columns]
    df_final_thiala = df_final_thiala[cols_existentes]
    
    # Gero o arquivo final agregado
    file_manager.salvar_csv_e_zip(df_final_thiala, "despesas_agregadas.csv", "Teste_thiala.zip")
    
    # ==========================================================
    # TERCEIRA FASE: Importação para o banco de dados MySQL
    # ==========================================================
    
    print("\n" + "="*60)
    print("FASE 3: Importando dados para o MySQL...")
    print("="*60)
    
    try:
        import insert_banco
        insert_banco.main()
        print("Importação para o banco concluída com sucesso!")
    except Exception as e:
        print(f"Aviso: Não foi possível importar para o banco: {e}")
        print("Verifique se o MySQL está rodando e as credenciais estão corretas.")
    
    # ==========================================================
    # QUARTA FASE: Execução das queries analíticas
    # ==========================================================
    
    print("\n" + "="*60)
    print("FASE 4: Executando queries analíticas...")
    print("="*60)
    
    try:
        import queries_analise
        queries_analise.main()
        print("Queries analíticas executadas com sucesso!")
    except Exception as e:
        print(f"Aviso: Não foi possível executar as queries: {e}")
    
    print("\n" + "="*60)
    print("PIPELINE COMPLETO!")
    print("="*60)

if __name__ == "__main__":
    main()

