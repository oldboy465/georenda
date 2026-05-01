import os
import json
import io
import folium
import pandas as pd
from flask import (
    Blueprint, render_template, request, redirect, url_for, 
    flash, session, current_app, send_file, Response
)
from werkzeug.utils import secure_filename
from flask_login import login_user, logout_user, login_required, current_user, UserMixin # Imports Login
from . import db, login_manager # Importa login_manager do init
from .models import Municipio, ClusterLabel
from .clustering import (
    carregar_e_limpar_dados, 
    preparar_dados_para_cluster, 
    calcular_elbow, 
    executar_kmeans_completo,
    predizer_novo_municipio
)

main_bp = Blueprint('main', __name__)

# --- Configuração de Usuário para Login ---
class User(UserMixin):
    def __init__(self, id):
        self.id = id

@login_manager.user_loader
def load_user(user_id):
    return User(user_id)

# --- Definição de Regiões ---
REGIOES = {
    'Norte': ['AC', 'AP', 'AM', 'PA', 'RO', 'RR', 'TO'],
    'Nordeste': ['AL', 'BA', 'CE', 'MA', 'PB', 'PE', 'PI', 'RN', 'SE'],
    'Centro-Oeste': ['DF', 'GO', 'MT', 'MS'],
    'Sudeste': ['ES', 'MG', 'RJ', 'SP'],
    'Sul': ['PR', 'RS', 'SC']
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'xlsx', 'xls', 'csv'}

def buscar_coords_por_ibge(codigo_ibge):
    try:
        caminho_csv = os.path.join(current_app.config['BASE_DIR'], 'municipios_brasil_lat_lon.csv')
        if not os.path.exists(caminho_csv):
            return None, None
        
        df = pd.read_csv(caminho_csv, dtype={'codigo_ibge': str})
        resultado = df[df['codigo_ibge'] == str(codigo_ibge)]
        
        if not resultado.empty:
            return float(resultado.iloc[0]['latitude']), float(resultado.iloc[0]['longitude'])
        return None, None
    except Exception as e:
        print(f"Erro ao buscar coords: {e}")
        return None, None

# --- Rota de Login ---
@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Validação simples conforme solicitado (eliete / fucape)
        if username == 'eliete' and password == 'fucape':
            user = User(id=username)
            login_user(user)
            flash('Login realizado com sucesso!')
            # Redireciona para onde o usuário queria ir ou para upload
            next_page = request.args.get('next')
            return redirect(next_page or url_for('main.upload'))
        else:
            flash('Usuário ou senha inválidos.')
    
    return render_template('login.html')

# --- Rota de Logout ---
@main_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Você saiu do sistema.')
    return redirect(url_for('main.login'))

# --- Rota 1: Upload (Protegida) ---
@main_bp.route('/', methods=['GET', 'POST'])
@login_required
def upload():
    # O template upload.html deve conter o fluxograma/imagem do manual
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('Nenhum ficheiro selecionado.')
            return redirect(request.url)
        file = request.files['file']
        if file.filename == '':
            flash('Nenhum ficheiro selecionado.')
            return redirect(request.url)
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            upload_folder = current_app.config['UPLOAD_FOLDER']
            os.makedirs(upload_folder, exist_ok=True)
            filepath = os.path.join(upload_folder, filename)
            file.save(filepath)
            
            session['filepath'] = filepath
            session.pop('selected_cols', None)
            session.pop('estatisticas', None)
            session.pop('metricas', None) # Limpa métricas antigas
            
            return redirect(url_for('main.setup'))
    return render_template('upload.html')

# --- Rota 2: Setup (Protegida) ---
@main_bp.route('/setup', methods=['GET', 'POST'])
@login_required
def setup():
    filepath = session.get('filepath')
    if not filepath:
        return redirect(url_for('main.upload'))
    
    df = carregar_e_limpar_dados(filepath)
    if df is None:
        flash('Erro ao ler ficheiro.')
        return redirect(url_for('main.upload'))
    
    colunas_numericas = df.select_dtypes(include=['float64', 'int64']).columns.tolist()
    elbow_data = [] 
    
    if request.method == 'POST':
        selected_cols = request.form.getlist('colunas')
        if not selected_cols:
            flash('Selecione pelo menos uma variável.')
        else:
            session['selected_cols'] = selected_cols
            if 'processar' in request.form:
                n_clusters = int(request.form.get('n_clusters', 3))
                return redirect(url_for('main.process', n_clusters=n_clusters))
            
            inercia = calcular_elbow(df, selected_cols)
            elbow_data = inercia

    return render_template('setup.html', colunas=colunas_numericas, elbow_data=elbow_data)

# --- Rota 3: Processamento (Protegida) ---
@main_bp.route('/process/<int:n_clusters>')
@login_required
def process(n_clusters):
    filepath = session.get('filepath')
    selected_cols = session.get('selected_cols')
    
    if not filepath or not selected_cols:
        return redirect(url_for('main.upload'))
    
    df = carregar_e_limpar_dados(filepath)
    
    # Executa K-Means e recebe métricas
    df_resultado, metricas, estatisticas = executar_kmeans_completo(df, selected_cols, n_clusters)
    
    # Limpa DB
    Municipio.query.delete()
    ClusterLabel.query.delete()
    
    # Cria Labels Iniciais
    cores_padrao = ['#3388ff', '#ff3333', '#33ff33', '#ffaa33', '#aa33ff', '#33ffff', '#ff33aa', '#aaaaaa', '#000000', '#ffffff']
    for i in range(n_clusters):
        cor = cores_padrao[i % len(cores_padrao)]
        label = ClusterLabel(
            cluster_index=i,
            nome=f"Cluster {i}",
            descricao="Sem descrição definida.",
            cor=cor
        )
        db.session.add(label)

    # Salva Municípios
    for index, row in df_resultado.iterrows():
        nome = row.get('Municipio') or row.get('Nome') or row.get('Município') or f"Mun-{index}"
        uf = row.get('UF') or row.get('Estado') or "XX"
        lat = row.get('latitude')
        lon = row.get('longitude')
        
        if pd.isna(lat): lat = None
        if pd.isna(lon): lon = None

        novo_mun = Municipio(
            nome=str(nome),
            uf=str(uf),
            cluster=int(row['Cluster']),
            latitude=lat,
            longitude=lon
        )
        dados_variaveis = {col: row[col] for col in selected_cols}
        novo_mun.set_dados(dados_variaveis)
        db.session.add(novo_mun)
    
    db.session.commit()
    
    # SALVA MÉTRICAS NA SESSÃO
    session['metricas'] = metricas
    session['estatisticas'] = estatisticas
    
    flash('Cálculo concluído.')
    return redirect(url_for('main.analysis'))

# --- Rota 4: Análise (Protegida) ---
@main_bp.route('/analysis')
@login_required
def analysis():
    estatisticas = session.get('estatisticas')
    metricas = session.get('metricas') # Recupera métricas
    
    if not estatisticas:
        return redirect(url_for('main.dashboard'))
        
    labels = ClusterLabel.query.order_by(ClusterLabel.cluster_index).all()
    
    return render_template('analysis.html', 
                           estatisticas=estatisticas, 
                           metricas=metricas, 
                           labels=labels)

# --- Rota 5: Salvar Labels (Protegida) ---
@main_bp.route('/save_labels', methods=['POST'])
@login_required
def save_labels():
    labels = ClusterLabel.query.all()
    
    # Itera sobre os labels existentes no banco e atualiza com o que veio do form
    for label in labels:
        idx = label.cluster_index
        # Os nomes dos inputs no HTML são: cluster_name_0, cluster_desc_0, etc.
        novo_nome = request.form.get(f'cluster_name_{idx}')
        nova_desc = request.form.get(f'cluster_desc_{idx}')
        nova_cor = request.form.get(f'cluster_color_{idx}')
        
        if novo_nome:
            label.nome = novo_nome
        if nova_desc:
            label.descricao = nova_desc
        if nova_cor:
            label.cor = nova_cor
            
    db.session.commit()
    flash('Grupos renomeados com sucesso!')
    return redirect(url_for('main.dashboard'))

# --- Rota 6: Dashboard (COM FILTROS E PROTEGIDA) ---
@main_bp.route('/dashboard')
@login_required
def dashboard():
    municipios = Municipio.query.all()
    labels = ClusterLabel.query.all()
    labels_dict = {l.cluster_index: {'nome': l.nome, 'cor': l.cor, 'desc': l.descricao} for l in labels}
    
    # --- Lógica de Filtros ---
    # Captura parâmetros da URL (GET)
    filtro_uf = request.args.get('filtro_uf')
    filtro_regiao = request.args.get('filtro_regiao')
    
    # Captura faixas de valores (se fornecidos)
    # Busca genérica: assume-se que os nomes das colunas contenham 'pib', 'ideb', 'saude'
    # ou que o usuário saiba o nome exato da coluna na base.
    min_pib = float(request.args.get('min_pib')) if request.args.get('min_pib') else None
    max_pib = float(request.args.get('max_pib')) if request.args.get('max_pib') else None
    
    min_ideb = float(request.args.get('min_ideb')) if request.args.get('min_ideb') else None
    max_ideb = float(request.args.get('max_ideb')) if request.args.get('max_ideb') else None
    
    min_saude = float(request.args.get('min_saude')) if request.args.get('min_saude') else None
    max_saude = float(request.args.get('max_saude')) if request.args.get('max_saude') else None

    municipios_filtrados = []
    
    for mun in municipios:
        dados = mun.get_dados()
        incluir = True
        
        # Filtro UF
        if filtro_uf and mun.uf != filtro_uf:
            incluir = False
            
        # Filtro Região
        if filtro_regiao and incluir:
            ufs_da_regiao = REGIOES.get(filtro_regiao, [])
            if mun.uf not in ufs_da_regiao:
                incluir = False
        
        # Filtros de Faixa (PIB, IDEB, Saúde)
        # Tenta encontrar as chaves no dicionário de dados que correspondam aos temas
        if incluir:
            for chave, valor in dados.items():
                chave_lower = chave.lower()
                
                # Lógica PIB
                if 'pib' in chave_lower:
                    if min_pib is not None and valor < min_pib: incluir = False
                    if max_pib is not None and valor > max_pib: incluir = False
                
                # Lógica IDEB
                if 'ideb' in chave_lower:
                    if min_ideb is not None and valor < min_ideb: incluir = False
                    if max_ideb is not None and valor > max_ideb: incluir = False
                
                # Lógica Saúde (mortalidade, obito, nascidos, saude)
                if any(x in chave_lower for x in ['saude', 'saúde', 'obito', 'nasc', 'mortalidade']):
                    if min_saude is not None and valor < min_saude: incluir = False
                    if max_saude is not None and valor > max_saude: incluir = False
        
        if incluir:
            municipios_filtrados.append(mun)
            
    # Prepara lista de UFs e Regiões para o template
    lista_ufs = sorted(list(set([m.uf for m in municipios])))
    lista_regioes = sorted(list(REGIOES.keys()))

    # Mapa Folium (Gera apenas com os filtrados)
    mapa = folium.Map(location=[-15.7801, -47.9292], zoom_start=4, tiles='CartoDB positron')
    camadas = {}
    for l in labels:
        camadas[l.cluster_index] = folium.FeatureGroup(name=l.nome)
    
    tem_coordenadas = False
    for mun in municipios_filtrados:
        if mun.latitude and mun.longitude:
            tem_coordenadas = True
            cluster_info = labels_dict.get(mun.cluster, {'nome': f'Cluster {mun.cluster}', 'cor': 'gray'})
            
            dados_html = "<br>".join([f"<b>{k}:</b> {v:.2f}" for k, v in mun.get_dados().items()])
            popup_content = f"""
            <div style="width:200px">
                <b>{mun.nome} - {mun.uf}</b><br>
                <span style="color:{cluster_info['cor']}"><b>{cluster_info['nome']}</b></span><br>
                <hr style="margin:5px 0">
                {dados_html}
            </div>
            """
            
            folium.CircleMarker(
                location=[mun.latitude, mun.longitude],
                radius=5,
                color=cluster_info['cor'],
                fill=True,
                fill_color=cluster_info['cor'],
                fill_opacity=0.7,
                popup=folium.Popup(popup_content, max_width=250),
                tooltip=f"{mun.nome} - {mun.uf}"
            ).add_to(camadas[mun.cluster])

    for camada in camadas.values():
        camada.add_to(mapa)
    folium.LayerControl(collapsed=False).add_to(mapa)

    mapa_html = mapa._repr_html_() if tem_coordenadas else None
    
    return render_template('dashboard.html', 
                           municipios=municipios_filtrados, 
                           labels=labels_dict, 
                           map_html=mapa_html,
                           lista_ufs=lista_ufs,
                           lista_regioes=lista_regioes)

# --- Rota 7: Export (Protegida) ---
@main_bp.route('/export/<format>')
@login_required
def export_data(format):
    municipios = Municipio.query.all()
    labels = ClusterLabel.query.all()
    labels_dict = {l.cluster_index: l.nome for l in labels}
    
    dados_export = []
    for mun in municipios:
        item = {
            'ID': mun.id, 'Nome': mun.nome, 'UF': mun.uf,
            'Cluster_ID': mun.cluster, 'Cluster_Nome': labels_dict.get(mun.cluster, 'N/A'),
            'Latitude': mun.latitude, 'Longitude': mun.longitude
        }
        item.update(mun.get_dados())
        dados_export.append(item)
    
    df = pd.DataFrame(dados_export)
    
    if format == 'excel':
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False)
        output.seek(0)
        return send_file(output, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name='georenda.xlsx')
    elif format == 'json':
        return Response(df.to_json(orient='records', force_ascii=False), mimetype='application/json', headers={'Content-Disposition': 'attachment;filename=georenda.json'})
    elif format == 'html':
        return Response(df.to_html(classes='table', index=False), mimetype='text/html', headers={'Content-Disposition': 'attachment;filename=georenda.html'})
        
    return redirect(url_for('main.dashboard'))

# --- Rota 8: Predict (Protegida) ---
@main_bp.route('/predict', methods=['GET', 'POST'])
@login_required
def predict():
    if request.method == 'POST':
        form_data = request.form.to_dict()
        cluster_previsto, dados_completos = predizer_novo_municipio(form_data)
        
        if cluster_previsto is not None:
            cod_ibge = form_data.get('Cod_IBGE_7')
            lat, lon = buscar_coords_por_ibge(cod_ibge)
            
            novo_mun = Municipio(
                nome=form_data.get('Municipio', 'Novo Mun'),
                uf=form_data.get('UF', 'XX'),
                cluster=cluster_previsto,
                latitude=lat, longitude=lon
            )
            novo_mun.set_dados(dados_completos)
            db.session.add(novo_mun)
            db.session.commit()
            flash(f"Novo município adicionado ao Cluster {cluster_previsto}!")
            return redirect(url_for('main.dashboard'))
        else:
            flash("Erro: Modelo não encontrado.")
    return render_template('predict.html')