import pandas as pd
import requests
import io

def gerar_arquivo_coordenadas():
    print("🚀 Iniciando gerador de base Lat/Lon v3.0 (Correção de Sufixos)...")

    # URLs do repositório
    url_municipios = "https://raw.githubusercontent.com/kelvins/municipios-brasileiros/main/csv/municipios.csv"
    url_estados = "https://raw.githubusercontent.com/kelvins/municipios-brasileiros/main/csv/estados.csv"

    try:
        # 1. Baixar Tabela de Municípios
        print("   ⬇️  Baixando tabela de municípios...")
        response_mun = requests.get(url_municipios)
        response_mun.raise_for_status()
        df_mun = pd.read_csv(io.StringIO(response_mun.content.decode('utf-8')))
        df_mun.columns = df_mun.columns.str.lower().str.strip()

        # 2. Baixar Tabela de Estados
        print("   ⬇️  Baixando tabela de estados...")
        response_est = requests.get(url_estados)
        response_est.raise_for_status()
        df_est = pd.read_csv(io.StringIO(response_est.content.decode('utf-8')))
        df_est.columns = df_est.columns.str.lower().str.strip()

        # 3. Cruzamento (Merge)
        print("   ⚙️  Cruzando dados...")
        # O Pandas cria sufixos _x (municipios) e _y (estados) para colunas iguais
        df_completo = pd.merge(df_mun, df_est, on="codigo_uf", how="inner")
        
        # 4. Seleção Inteligente das Colunas
        # Baseado no teu erro, sabemos que existem latitude_x e latitude_y
        
        # Nome do município (está na tabela da esquerda -> _x)
        col_nome = 'nome_x' if 'nome_x' in df_completo.columns else 'nome'
        
        # Latitude e Longitude (queremos as do município -> _x)
        col_lat = 'latitude_x' if 'latitude_x' in df_completo.columns else 'latitude'
        col_lon = 'longitude_x' if 'longitude_x' in df_completo.columns else 'longitude'
        
        # Sigla da UF (geralmente só tem na tabela de estados ou chama-se uf)
        col_uf = 'uf' 

        print(f"      - Usando coluna de nome: {col_nome}")
        print(f"      - Usando coluna de latitude: {col_lat}")

        # Seleciona apenas as colunas desejadas
        df_final = df_completo[['codigo_ibge', col_nome, col_uf, col_lat, col_lon]].copy()
        
        # Renomeia para o padrão exato que o teu sistema exige
        df_final.columns = ['codigo_ibge', 'nome_municipio', 'uf', 'latitude', 'longitude']

        # 5. Salvar
        nome_arquivo = "municipios_brasil_lat_lon.csv"
        df_final.to_csv(nome_arquivo, index=False, encoding='utf-8')
        
        print(f"\n✅ SUCESSO! Arquivo '{nome_arquivo}' gerado.")
        print(f"   Total de cidades processadas: {len(df_final)}")
        print("   Colunas finais:", list(df_final.columns))
        print("\n   Agora podes rodar 'python run.py' novamente!")

    except Exception as e:
        print(f"\n❌ ERRO: {e}")
        print("   Mostre este erro ao suporte se persistir.")

if __name__ == "__main__":
    gerar_arquivo_coordenadas()