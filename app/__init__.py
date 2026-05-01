from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager # Importação necessária para o Login
from config import Config

# Inicializa o objeto da Base de Dados (ainda sem estar ligado à app)
db = SQLAlchemy()

# Inicializa o Login Manager
login_manager = LoginManager()

def create_app():
    """
    Função 'Fábrica' que cria a aplicação Flask.
    Isto permite criar múltiplas instâncias se necessário (útil para testes).
    """
    app = Flask(__name__)
    
    # Carrega as configurações do config.py
    app.config.from_object(Config)

    # Liga a Base de Dados à aplicação
    db.init_app(app)

    # Configura o Login Manager na aplicação
    login_manager.init_app(app)
    # Define qual é a rota de login para redirecionar usuários não autenticados
    login_manager.login_view = 'main.login'
    login_manager.login_message = "Por favor, faça login para acessar esta página."

    # O 'app_context' é necessário para aceder a partes da app que precisam de contexto
    with app.app_context():
        # Importa as rotas (Blueprint)
        from . import routes
        
        # Regista as rotas na aplicação
        app.register_blueprint(routes.main_bp)

        # Cria as tabelas na base de dados automaticamente se não existirem
        db.create_all()

    return app