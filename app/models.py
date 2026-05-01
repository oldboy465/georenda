from . import db
import json
from sqlalchemy.orm import validates

class Municipio(db.Model):
    """
    MODELO DE DADOS: MUNICÍPIOS
    Representa a tabela principal 'municipios' no banco de dados SQLite.
    Cada linha aqui é uma cidade com seu cluster e dados associados.
    """
    __tablename__ = 'municipios'

    # --- Colunas Principais ---
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False, index=True) # Indexado para busca rápida
    uf = db.Column(db.String(2), nullable=False)
    
    # --- Classificação (IA) ---
    # O número do cluster gerado pelo K-Means (0, 1, 2...)
    cluster = db.Column(db.Integer, nullable=True)
    
    # --- Dados Variáveis (Flexibilidade) ---
    # Guardamos os dados do Excel (PIB, População, etc) como um texto JSON.
    # Isso permite que o sistema funcione com QUALQUER Excel, sem mudar o código.
    dados_json = db.Column(db.Text, nullable=True)
    
    # --- Geolocalização (Mapa) ---
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)

    def set_dados(self, dados_dict):
        """
        Serializa um dicionário Python para texto JSON para armazenamento.
        Trata tipos específicos do Numpy que podem causar erro.
        """
        if dados_dict:
            try:
                # Função auxiliar para converter tipos numpy (int64, float64) para nativos
                def converter_tipos(o):
                    if hasattr(o, 'item'): return o.item() # Converte numpy types
                    return o
                
                self.dados_json = json.dumps(dados_dict, default=converter_tipos)
            except Exception as e:
                print(f"Erro ao serializar dados para JSON: {e}")
                self.dados_json = "{}"
        else:
            self.dados_json = "{}"

    def get_dados(self):
        """
        Deserializa o texto JSON do banco de volta para um Dicionário Python.
        Útil para mostrar dados no HTML.
        """
        if self.dados_json:
            try:
                return json.loads(self.dados_json)
            except json.JSONDecodeError:
                return {}
        return {}

    def to_dict(self):
        """Retorna uma representação em dicionário do objeto (útil para APIs/JSON)."""
        return {
            'id': self.id,
            'nome': self.nome,
            'uf': self.uf,
            'cluster': self.cluster,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'dados': self.get_dados()
        }

    def __repr__(self):
        return f'<Municipio {self.nome}-{self.uf} | Cluster: {self.cluster}>'


class ClusterLabel(db.Model):
    """
    MODELO DE DADOS: RÓTULOS DOS CLUSTERS
    Guarda as personalizações do utilizador (Nomes, Cores, Descrições).
    Isso permite mudar 'Cluster 0' para 'Alto Rendimento'.
    """
    __tablename__ = 'cluster_labels'

    id = db.Column(db.Integer, primary_key=True)
    
    # Índice do cluster (o número matemático: 0, 1, 2...)
    cluster_index = db.Column(db.Integer, nullable=False, unique=True)
    
    # O nome amigável que o utilizador escolheu
    nome = db.Column(db.String(100), nullable=False, default="Novo Grupo")
    
    # Descrição longa para explicar o que o grupo significa
    descricao = db.Column(db.Text, nullable=True)
    
    # Cor hexadecimal para pintar as bolinhas no mapa
    cor = db.Column(db.String(7), default="#3388ff")

    def __repr__(self):
        return f'<ClusterLabel {self.cluster_index}: {self.nome}>'