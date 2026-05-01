import pandas as pd
import numpy as np
import os
import joblib
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score, calinski_harabasz_score
from flask import current_app

def carregar_e_limpar_dados(filepath):
    """
    Lê o ficheiro Excel ou CSV enviado pelo utilizador.
    Trata erros de leitura e remove linhas vazias.
    """
    try:
        if filepath.endswith('.csv'):
            try:
                # Tenta utf-8 primeiro, depois latin1
                df = pd.read_csv(filepath, encoding='utf-8', sep=None, engine='python')
            except UnicodeDecodeError:
                df = pd.read_csv(filepath, encoding='latin1', sep=None, engine='python')
        else:
            df = pd.read_excel(filepath)
        
        # Remove linhas onde todas as colunas são nulas
        df = df.dropna(how='all')
        return df
    except Exception as e:
        print(f"Erro ao ler ficheiro: {e}")
        return None

def preparar_dados_para_cluster(df, colunas_selecionadas):
    """
    Normaliza os dados para o algoritmo K-Means.
    Retorna os dados normalizados, o objeto scaler treinado e os índices originais.
    """
    # Converte colunas para numérico, forçando erros a NaN
    dados_filtrados = df[colunas_selecionadas].apply(pd.to_numeric, errors='coerce')
    
    # Remove linhas que tenham algum valor nulo nas colunas selecionadas
    # (Importante para não quebrar o K-Means)
    dados_filtrados = dados_filtrados.dropna()
    
    scaler = StandardScaler()
    dados_normalizados = scaler.fit_transform(dados_filtrados)
    
    # Retorna também o índice original para podermos reconstruir o DataFrame depois
    return dados_normalizados, scaler, dados_filtrados.index

def calcular_elbow(df, colunas_selecionadas):
    """Calcula a inércia para o gráfico do cotovelo."""
    dados_norm, _, _ = preparar_dados_para_cluster(df, colunas_selecionadas)
    inercia = []
    
    # Limita o máximo de clusters se tivermos poucos dados
    max_k = min(11, len(dados_norm))
    
    for k in range(1, max_k):
        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        kmeans.fit(dados_norm)
        inercia.append(kmeans.inertia_)
        
    return inercia

def calcular_metricas_validacao(dados_normalizados, labels):
    """
    Calcula Silhouette e Calinski-Harabasz.
    Estas métricas são essenciais para avaliar a qualidade da separação.
    """
    try:
        # Silhouette só funciona se houver mais de 1 cluster e menos que N amostras
        if len(set(labels)) < 2 or len(set(labels)) >= len(dados_normalizados):
            return 0, 0
            
        sil = silhouette_score(dados_normalizados, labels)
        ch = calinski_harabasz_score(dados_normalizados, labels)
        return sil, ch
    except Exception as e:
        print(f"Erro ao calcular métricas: {e}")
        return 0, 0

def gerar_estatisticas_descritivas(df, colunas_selecionadas):
    """
    Gera estatísticas completas (n, média, desvio, min, max, quartis) por cluster.
    Formato de retorno: { 'Variavel_1': { 0: {mean: x, std: y...}, 1: {...} }, ... }
    """
    stats_dict = {}
    for col in colunas_selecionadas:
        # O describe() já retorna count, mean, std, min, 25%, 50%, 75%, max
        desc = df.groupby('Cluster')[col].describe()
        stats_dict[col] = desc.to_dict(orient='index')
    return stats_dict

def adicionar_coordenadas(df):
    """
    Cruza os dados do Excel com a base 'municipios_brasil_lat_lon.csv' 
    para obter Latitude e Longitude. Prioriza o Código IBGE.
    """
    try:
        caminho_lat_lon = os.path.join(current_app.config['BASE_DIR'], 'municipios_brasil_lat_lon.csv')
        
        if not os.path.exists(caminho_lat_lon):
            print("AVISO: Ficheiro de coordenadas não encontrado.")
            return df

        # Carrega o CSV de coordenadas garantindo que o código seja string
        df_geo = pd.read_csv(caminho_lat_lon, dtype={'codigo_ibge': str})
        
        # Procura coluna de Código IBGE no Excel do utilizador
        col_ibge_user = next((c for c in df.columns if c.lower() in ['cod_ibge_7', 'codigo_ibge', 'ibge', 'cod_ibge']), None)
        
        if col_ibge_user:
            # Tratamento para garantir formato string limpo
            df[col_ibge_user] = df[col_ibge_user].astype(str).str.replace(r'\.0$', '', regex=True)
            
            # Left Join: Mantém dados originais, traz lat/lon onde der match
            df_merged = pd.merge(
                df, 
                df_geo[['codigo_ibge', 'latitude', 'longitude']], 
                left_on=col_ibge_user,
                right_on='codigo_ibge',
                how='left'
            )
            # Remove a coluna duplicada do código vinda do CSV (se existir)
            if 'codigo_ibge' in df_merged.columns and col_ibge_user != 'codigo_ibge':
                df_merged = df_merged.drop(columns=['codigo_ibge'])
                
            return df_merged

        else:
            # Backup: Cruzamento por Nome + UF
            col_nome = next((c for c in df.columns if c.lower() in ['municipio', 'município', 'nome']), None)
            col_uf = next((c for c in df.columns if c.lower() in ['uf', 'estado']), None)
            
            if col_nome and col_uf:
                df['key_nome'] = df[col_nome].astype(str).str.upper().str.strip()
                df['key_uf'] = df[col_uf].astype(str).str.upper().str.strip()
                df_geo['key_nome'] = df_geo['nome_municipio'].astype(str).str.upper().str.strip()
                df_geo['key_uf'] = df_geo['uf'].astype(str).str.upper().str.strip()
                
                df_merged = pd.merge(
                    df, 
                    df_geo[['key_nome', 'key_uf', 'latitude', 'longitude']], 
                    on=['key_nome', 'key_uf'], 
                    how='left'
                )
                return df_merged.drop(columns=['key_nome', 'key_uf'])
            
            return df
            
    except Exception as e:
        print(f"Erro no Geocoding: {e}")
        return df

def executar_kmeans_completo(df, colunas_selecionadas, n_clusters):
    """
    Pipeline completo: Normaliza -> K-Means -> Métricas -> Estatísticas -> Lat/Lon.
    """
    # 1. Preparar e Normalizar
    dados_norm, scaler, indices_validos = preparar_dados_para_cluster(df, colunas_selecionadas)
    
    # DataFrame apenas com linhas válidas
    df_processado = df.loc[indices_validos].copy()
    
    # 2. Clusterização
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    clusters = kmeans.fit_predict(dados_norm)
    df_processado['Cluster'] = clusters
    
    # 3. Métricas (AQUI ESTAVAM FALTANDO ou não sendo retornadas corretamente)
    sil, ch = calcular_metricas_validacao(dados_norm, clusters)
    
    # 4. Estatísticas Descritivas
    stats = gerar_estatisticas_descritivas(df_processado, colunas_selecionadas)
    
    # 5. Adicionar Coordenadas
    df_final = adicionar_coordenadas(df_processado)
    
    # 6. Salvar Artefactos para Predição
    medias_para_imputacao = df_processado[colunas_selecionadas].mean().to_dict()
    
    artefactos = {
        'model': kmeans,
        'scaler': scaler,
        'features': colunas_selecionadas,
        'medias': medias_para_imputacao
    }
    
    try:
        caminho_modelo = os.path.join(current_app.config['UPLOAD_FOLDER'], 'model_state.pkl')
        joblib.dump(artefactos, caminho_modelo)
    except Exception as e:
        print(f"Aviso: Não foi possível salvar o modelo. {e}")
    
    # Empacota as métricas num dicionário para enviar ao front-end
    metricas = {
        'silhouette': float(sil),
        'calinski_harabasz': float(ch)
    }
    
    return df_final, metricas, stats

def predizer_novo_municipio(dados_form_dict):
    """
    Recebe um dicionário com dados de um novo município.
    """
    try:
        caminho_modelo = os.path.join(current_app.config['UPLOAD_FOLDER'], 'model_state.pkl')
        if not os.path.exists(caminho_modelo):
            return None, None
            
        artefactos = joblib.load(caminho_modelo)
        kmeans = artefactos['model']
        scaler = artefactos['scaler']
        cols = artefactos['features']
        medias = artefactos['medias']
        
        # Prepara os dados de entrada
        dados_input = {}
        
        for col in cols:
            valor_usuario = dados_form_dict.get(col)
            
            if valor_usuario is None or valor_usuario == '':
                dados_input[col] = medias.get(col, 0)
            else:
                try:
                    dados_input[col] = float(valor_usuario)
                except ValueError:
                    dados_input[col] = medias.get(col, 0)
        
        # Predição
        df_input = pd.DataFrame([dados_input])
        X_input = scaler.transform(df_input)
        cluster_predito = kmeans.predict(X_input)[0]
        
        return int(cluster_predito), dados_input
        
    except Exception as e:
        print(f"Erro na predição: {e}")
        return None, None