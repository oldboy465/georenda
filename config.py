import os

class Config:
    # Define a diretoria base do projeto
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

    # Chave de segurança (Importante para sessões do Flask)
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'uma-chave-secreta-muito-segura-123'

    # Configuração da Base de Dados SQLite
    # O ficheiro será criado automaticamente na pasta raiz com o nome 'municipios.db'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(BASE_DIR, 'municipios.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Configuração de Uploads
    # Pasta onde os ficheiros Excel temporários serão guardados
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
    
    # Limite máximo de tamanho do ficheiro (ex: 16 MB)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024