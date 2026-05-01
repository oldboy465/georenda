from app import create_app

# Cria a aplicação usando a "fábrica" definida em __init__.py
app = create_app()

# DEFINIÇÃO OBRIGATÓRIA PARA O LOGIN:
# A secret_key é necessária para criptografar os cookies da sessão do usuário.
# Sem isso, o login da 'eliete' não funcionará.
app.secret_key = 'fucape_geo_renda_secret'

if __name__ == '__main__':
    # debug=True permite que o servidor reinicie sozinho quando mudas o código
    # e mostra erros detalhados no navegador.
    app.run(debug=True)