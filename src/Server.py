#
# Importar as bibliotecas necessárias
import json
import logging
import os
import re
import secrets

from flask import (Flask, jsonify, redirect, render_template, request,
                   send_file, session, url_for)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from .Utils_DB import connectMySQL
from .mailer_stmplib import send_auth_email_smtplib

#
# Flask application object (app) no contexto do módulo Python currente
#
app = Flask(__name__)
app.url_map.strict_slashes = False

app.config['TEMPLATES_AUTO_RELOAD'] = True

#
# Ativar o nível de log para debug
#
logging.basicConfig(level=logging.DEBUG)

# Pasta das fotografias e ficheiro com as definições do e-mail (caminhos relativos à pasta onde o servidor arranca)
PASTA_FOTOS = "src/static/images/profile"

#Os documentos ficam fora da pasta static, porque só o candidato e o júri os podem ver
PASTA_DOCUMENTOS = "src/documentos"

#Tamanho máximo do documento (5 MB)
MAX_DOCUMENTO = 5 * 1024 * 1024
FICHEIRO_SETTINGS = "src/private/settings.json"

# O link de confirmação vale 5 minutos (300 segundos)
TOKEN_MAX_AGE = 300

# Texto que a função de envio devolve quando o e-mail é enviado
ENVIO_OK = "Email enviado com sucesso"

#Lista de expressões regulares
#São usadas aqui no servidor e nos templates (atributo pattern), por isso o browser e o servidor aceitam os mesmos valores
REGEX_NUMERO = r"^[1-9][0-9]{0,8}$"
REGEX_NOME = r"^[A-Za-zÀ-ÖØ-öø-ÿ]+(?:[ '\x2D][A-Za-zÀ-ÖØ-öø-ÿ]+)*$"
REGEX_TELEFONE = r"^\+351 9[0-9]{8}$"
REGEX_EMAIL = r"^[A-Za-z0-9._%+\x2D]+@[A-Za-z0-9.\x2D]+\.[A-Za-z]{2,}$"
REGEX_NIF = r"^[0-9]{9}$"
REGEX_PASSWORD = r"^(?=.*[A-Za-z])(?=.*[0-9]).{8,}$"
REGEX_EXTENSAO_FOTO = r"^\.(jpg|jpeg|png|gif|webp)$"
REGEX_EXTENSAO_DOCUMENTO = r"^\.pdf$"
REGEX_ANO_LETIVO = r"^[0-9]{4}/[0-9]{4}$"
REGEX_VAGAS = r"^[1-9][0-9]{0,2}$"
REGEX_PONTUACAO = r"^(?:20(?:[.,]0{1,2})?|1?[0-9](?:[.,][0-9]{1,2})?)$"

#Os templates recebem as expressões regulares neste dicionário
REGEXES = {
    "nome": REGEX_NOME,
    "telefone": REGEX_TELEFONE,
    "email": REGEX_EMAIL,
    "nif": REGEX_NIF,
    "password": REGEX_PASSWORD,
    "extensao_foto": REGEX_EXTENSAO_FOTO,
    "ano_letivo": REGEX_ANO_LETIVO,
    "vagas": REGEX_VAGAS,
    "pontuacao": REGEX_PONTUACAO
}

#Estados de uma candidatura e o texto que se mostra ao utilizador
ESTADOS = {
    "submetida": "Submetida",
    "em_avaliacao": "Em avaliação",
    "aceite": "Aceite",
    "lista_espera": "Lista de espera",
    "rejeitada": "Rejeitada"
}

#Para que estados o júri pode passar uma candidatura, a partir do estado atual
TRANSICOES = {
    "submetida": ["em_avaliacao"],
    "em_avaliacao": ["aceite", "rejeitada"]
}

#Estados em que o candidato pode eliminar a sua candidatura (depois de aceite ou rejeitada já não)
ESTADOS_ELIMINAVEIS = ["submetida", "em_avaliacao"]

#Estados em que o candidato ainda pode editar a candidatura
ESTADOS_EDITAVEIS = ["submetida"]

#Perfis que um utilizador pode ter
PERFIS = ["candidato", "juri", "administrador"]

#Tamanho máximo da justificação de uma decisão
MAX_JUSTIFICACAO = 1000

#
# A chave secreta assina o cookie da sessão e os links de confirmação.
# Vem da variável de ambiente SECRET_KEY (ficheiro .env), não está escrita no código.
# Se não existir, gera-se uma chave temporária (muda sempre que o servidor reinicia).
#
chaveSecreta = os.environ.get("SECRET_KEY")
if not chaveSecreta:
    chaveSecreta = secrets.token_hex(32)
    logging.warning("SECRET_KEY não definida: foi gerada uma chave temporária.")
app.config["SECRET_KEY"] = chaveSecreta

#Cria e verifica os tokens dos links de confirmação
serializer = URLSafeTimedSerializer(chaveSecreta, salt="confirmar-conta")

#
# Função auxiliar para ler dados JSON (em formato utf-8) de um ficheiro
#
def loadData(fName):
    logging.debug(f"Loading data from {fName}...")

    with open(fName, encoding='utf-8') as f:
        data = json.load(f)

    return data

#Esta função vai receber um valor e uma expressão regular, se o texto cumprir com a regra então retorna True, se não, retorna False
def valida(valor, rg):
    if re.fullmatch(rg, valor):
        return True
    else:
        return False

#Mostra uma página com uma mensagem para o utilizador
def mensagem(titulo, msg, codigo=200, tipo="info", link=None, textoLink=None):
    return render_template("MensagemT.html", titulo=titulo, msg=msg, tipo=tipo,
                           link=link, textoLink=textoLink), codigo

#Quando não há sessão iniciada, vai para o login e guarda a página pedida em "next" para voltar a ela depois
def redirecionarParaLogin():
    voltar = ""
    if request.method == "GET":
        voltar = request.full_path.rstrip("?")
    return redirect(url_for("login", next=voltar))

#Só aceita endereços do próprio site (começam por "/"), para não redirecionar o utilizador para outro site
def destinoSeguro(destino):
    if destino.startswith("/") and not destino.startswith("//"):
        return destino
    return url_for("listaMestrados")

#
# Validação dos dados no servidor (com as mesmas expressões regulares do browser)
#
def validarMestrado(dados):
    erros = []

    if not dados["nome"] or len(dados["nome"]) > 150:
        erros.append("Nome: indica um nome com até 150 caracteres.")
    if not dados["descricao"]:
        erros.append("Descrição: não pode estar vazia.")
    if not valida(dados["ano_letivo"], REGEX_ANO_LETIVO):
        erros.append("Ano letivo: usa o formato 2026/2027.")
    if not valida(dados["vagas"], REGEX_VAGAS):
        erros.append("Vagas: indica um número entre 1 e 999.")

    return erros

def validarCandidatura(dados, foto, documento, obrigatorio):
    erros = []

    if not valida(dados["nif"], REGEX_NIF):
        erros.append("NIF inválido: deve ter exatamente 9 dígitos.")
    if not valida(dados["telefone"], REGEX_TELEFONE):
        erros.append("Telemóvel: usa o formato +351 912345678.")

    #A foto é opcional, mas se existir tem de ter uma extensão permitida
    if foto and foto.filename:
        extensao = os.path.splitext(foto.filename)[1].lower()
        if not valida(extensao, REGEX_EXTENSAO_FOTO):
            erros.append("A foto deve ter extensão jpg, jpeg, png, gif ou webp.")

    #O documento tem de ser um PDF com no máximo 5 MB
    if documento and documento.filename:
        extensao = os.path.splitext(documento.filename)[1].lower()
        if not valida(extensao, REGEX_EXTENSAO_DOCUMENTO):
            erros.append("O documento deve ser um ficheiro PDF.")
        else:
            documento.seek(0, os.SEEK_END)
            tamanho = documento.tell()
            documento.seek(0)
            if tamanho > MAX_DOCUMENTO:
                erros.append("O documento deve ter no máximo 5 MB.")
    elif obrigatorio:
        erros.append("O documento é obrigatório.")

    return erros

def validarRegisto(dados, password, confirmar):
    erros = []

    if not valida(dados["nome"], REGEX_NOME):
        erros.append("Nome inválido: usa só letras, espaços, apóstrofos e hífenes.")
    if not valida(dados["email"], REGEX_EMAIL):
        erros.append("E-mail inválido.")

    if not valida(password, REGEX_PASSWORD):
        erros.append("A palavra-passe deve ter pelo menos 8 caracteres, com uma letra e um número.")
    elif password != confirmar:
        erros.append("A confirmação da palavra-passe não coincide.")

    return erros

#
# Funções para aceder à base de dados (MySQL)
#
#Apaga as contas que não foram confirmadas dentro do prazo
def limparContasExpiradas():
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM utilizadores "
                "WHERE confirmado = 0 AND criado_em < NOW() - INTERVAL %s SECOND",
                (TOKEN_MAX_AGE,)
            )
        connection.commit()

def obterUtilizadorPorEmail(email):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT id, nome, password_hash, perfil, confirmado FROM utilizadores WHERE email = %s",
                (email,)
            )
            return cursor.fetchone()

#Devolve todos os mestrados e, para cada um, a candidatura deste utilizador (ou None se não tiver)
def listarMestrados(utilizador_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT m.id, m.nome, m.ano_letivo, m.vagas, "
                "c.numero AS candidatura_numero, c.estado AS candidatura_estado "
                "FROM mestrados m "
                "LEFT JOIN candidaturas c ON c.mestrado_id = m.id AND c.utilizador_id = %s "
                "ORDER BY m.nome, m.ano_letivo",
                (utilizador_id,)
            )
            return cursor.fetchall()

#Devolve um mestrado e quantas vagas já estão ocupadas por candidaturas aceites
def obterMestrado(id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT m.id, m.nome, m.descricao, m.ano_letivo, m.vagas, "
                "(SELECT COUNT(*) FROM candidaturas WHERE mestrado_id = m.id AND estado = 'aceite') AS aceites "
                "FROM mestrados m WHERE m.id = %s",
                (id,)
            )
            return cursor.fetchone()

def existeMestrado(nome, ano_letivo):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM mestrados WHERE nome = %s AND ano_letivo = %s",
                (nome, ano_letivo)
            )
            return cursor.fetchone() is not None

#Guarda um mestrado novo e devolve o id que a base de dados lhe deu
def guardarMestrado(mestrado):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO mestrados (nome, descricao, ano_letivo, vagas) VALUES (%s, %s, %s, %s)",
                (mestrado["nome"], mestrado["descricao"], mestrado["ano_letivo"], mestrado["vagas"])
            )
            id = cursor.lastrowid
        connection.commit()
    return id

def obterCandidaturaDoUtilizador(utilizador_id, mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT numero, estado FROM candidaturas WHERE utilizador_id = %s AND mestrado_id = %s",
                (utilizador_id, mestrado_id)
            )
            return cursor.fetchone()

#Guarda uma candidatura nova (o estado começa em "submetida") e devolve o número que lhe foi dado
def guardarCandidatura(candidatura):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO candidaturas (utilizador_id, mestrado_id, nif, telefone, foto_perfil, documento) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (candidatura["utilizador_id"], candidatura["mestrado_id"], candidatura["nif"],
                 candidatura["telefone"], candidatura["foto_perfil"], candidatura["documento"])
            )
            numero = cursor.lastrowid
        connection.commit()
    return numero

def listarMinhasCandidaturas(utilizador_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT c.numero, c.estado, c.data_submissao, m.nome AS mestrado_nome, m.ano_letivo "
                "FROM candidaturas c JOIN mestrados m ON m.id = c.mestrado_id "
                "WHERE c.utilizador_id = %s ORDER BY c.data_submissao DESC",
                (utilizador_id,)
            )
            return cursor.fetchall()

#As candidaturas de um mestrado, com as melhores pontuações primeiro
def listarCandidaturasDoMestrado(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT c.numero, c.estado, c.pontuacao, c.data_submissao, u.nome AS candidato_nome "
                "FROM candidaturas c JOIN utilizadores u ON u.id = c.utilizador_id "
                "WHERE c.mestrado_id = %s ORDER BY c.pontuacao DESC, c.data_submissao",
                (mestrado_id,)
            )
            return cursor.fetchall()

#Só entram na seriação as candidaturas que já têm pontuação; em caso de empate fica primeiro a mais antiga
def listarSeriacao(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT c.numero, c.estado, c.pontuacao, u.nome AS candidato_nome "
                "FROM candidaturas c JOIN utilizadores u ON u.id = c.utilizador_id "
                "WHERE c.mestrado_id = %s AND c.pontuacao IS NOT NULL "
                "ORDER BY c.pontuacao DESC, c.data_submissao",
                (mestrado_id,)
            )
            return cursor.fetchall()

#Devolve uma candidatura com os dados do mestrado, do candidato e das vagas ocupadas
def obterCandidatura(numero):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT c.numero, c.utilizador_id, c.mestrado_id, c.nif, c.telefone, c.foto_perfil, c.documento, "
                "c.estado, c.pontuacao, c.data_submissao, "
                "m.nome AS mestrado_nome, m.ano_letivo, m.vagas, "
                "(SELECT COUNT(*) FROM candidaturas WHERE mestrado_id = m.id AND estado = 'aceite') AS aceites, "
                "u.nome AS candidato_nome, u.email AS candidato_email "
                "FROM candidaturas c "
                "JOIN mestrados m ON m.id = c.mestrado_id "
                "JOIN utilizadores u ON u.id = c.utilizador_id "
                "WHERE c.numero = %s",
                (numero,)
            )
            return cursor.fetchone()

#Atualiza o estado e guarda a decisão (com a justificação) na tabela decisoes
def atualizarEstado(numero, estado_anterior, estado, pontuacao, autor_id, justificacao):
    tipo = "admissao"
    if estado == "em_avaliacao":
        tipo = "avaliacao"

    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE candidaturas SET estado = %s, pontuacao = %s WHERE numero = %s",
                (estado, pontuacao, numero)
            )
            cursor.execute(
                "INSERT INTO decisoes (candidatura_numero, autor_id, tipo, estado_anterior, estado_novo, justificacao) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (numero, autor_id, tipo, estado_anterior, estado, justificacao)
            )
        connection.commit()

#Devolve a justificação mais recente da candidatura, ou None se não houver nenhuma
def obterJustificacao(numero):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT justificacao FROM decisoes "
                "WHERE candidatura_numero = %s AND justificacao IS NOT NULL "
                "ORDER BY id DESC LIMIT 1",
                (numero,)
            )
            return cursor.fetchone()

#Devolve todas as decisões da candidatura, da mais antiga para a mais recente
def listarDecisoes(numero):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT d.estado_anterior, d.estado_novo, d.justificacao, d.data_decisao, u.nome AS autor_nome "
                "FROM decisoes d JOIN utilizadores u ON u.id = d.autor_id "
                "WHERE d.candidatura_numero = %s ORDER BY d.id",
                (numero,)
            )
            return cursor.fetchall()

def atualizarCandidatura(numero, nif, telefone, foto_perfil, documento):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE candidaturas SET nif = %s, telefone = %s, foto_perfil = %s, documento = %s WHERE numero = %s",
                (nif, telefone, foto_perfil, documento, numero)
            )
        connection.commit()

#Apaga a candidatura, mas só se for deste utilizador
def apagarCandidatura(numero, utilizador_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            #Primeiro apagam-se as decisões, porque dependem da candidatura
            cursor.execute(
                "DELETE d FROM decisoes d JOIN candidaturas c ON c.numero = d.candidatura_numero "
                "WHERE c.numero = %s AND c.utilizador_id = %s",
                (numero, utilizador_id)
            )
            cursor.execute(
                "DELETE FROM candidaturas WHERE numero = %s AND utilizador_id = %s",
                (numero, utilizador_id)
            )
        connection.commit()

#
# Registo e confirmação por e-mail
#
def enviarEmailConfirmacao(email, nome):
    #Cria o token (assinado com a chave secreta) e o link de confirmação
    token = serializer.dumps(email)
    link = url_for("confirmar_conta", token=token, _external=True)

    minutos = TOKEN_MAX_AGE // 60
    html = (
        f"<p>Olá {nome},</p>"
        f"<p>Para ativares a tua conta, clica no link:</p>"
        f'<p><a href="{link}">{link}</a></p>'
        f"<p>O link é válido durante {minutos} minutos e só pode ser usado uma vez.</p>"
    )

    #O servidor, a porta e o utilizador estão no settings.json
    config = loadData(FICHEIRO_SETTINGS)["email_settings"]

    #A palavra-passe do e-mail vem da variável de ambiente SMTP_PASSWORD
    password = os.environ.get("SMTP_PASSWORD", "")
    if not password:
        return False, "A variável de ambiente SMTP_PASSWORD não está definida."

    resultado = send_auth_email_smtplib(
        smtp_server=config["SMTPHostName"],
        use_ssl=config["StartTLS"],
        port=config["SMTPPortNumber"],
        timeout=config["Timeout"],
        login=config["UserName"],
        password=password,
        from_email=config["SenderEmail"],
        to_list=email,
        cc_list=None,
        bcc_list=None,
        subject="Confirma a tua conta",
        message=html,
        ca_file=config.get("CAFile")
    )

    if resultado.get("status") == ENVIO_OK:
        return True, None
    return False, resultado.get("error", resultado.get("status"))

#Cria a conta e envia o e-mail como uma só operação: se o e-mail falhar, faz rollback e a conta não fica criada
#Devolve (None, 200) se correu bem, ou (mensagem de erro, código HTTP)
def criarConta(nome, email, password):
    if obterUtilizadorPorEmail(email):
        return "Já existe uma conta com esse e-mail.", 409

    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO utilizadores (nome, email, password_hash) VALUES (%s, %s, %s)",
                (nome, email, generate_password_hash(password))
            )

        enviado, detalhe = enviarEmailConfirmacao(email, nome)
        if not enviado:
            connection.rollback()
            logging.error("Registo cancelado, e-mail não enviado: %s", detalhe)
            return "Não foi possível enviar o e-mail de confirmação. A conta não foi criada.", 502

        connection.commit()
        return None, 200

@app.route('/registo', methods=['GET', 'POST'])
def registo():
    logging.debug("Route /registo called...")

    if "user_id" in session:
        return redirect(url_for("listaMestrados"))

    if request.method == "GET":
        return render_template("RegistoT.html", regexes=REGEXES, dados={}, erros=[])

    dados = {
        "nome": request.form.get("nome", "").strip(),
        "email": request.form.get("email", "").strip().lower()
    }
    password = request.form.get("password", "")
    confirmar = request.form.get("confirmar_password", "")

    erros = validarRegisto(dados, password, confirmar)
    if erros:
        return render_template("RegistoT.html", regexes=REGEXES, dados=dados, erros=erros), 400

    limparContasExpiradas()
    erro, codigo = criarConta(dados["nome"], dados["email"], password)
    if erro:
        return render_template("RegistoT.html", regexes=REGEXES, dados=dados, erros=[erro]), codigo

    return mensagem(
        "Verifica o teu e-mail",
        f"Enviámos um link de confirmação para {dados['email']}. "
        f"O link é válido durante {TOKEN_MAX_AGE // 60} minutos e só pode ser usado uma vez.",
        tipo="ok"
    )

@app.route('/confirmar/<token>')
def confirmar_conta(token):
    logging.debug("Route /confirmar called...")

    #Verifica a assinatura do token e se ainda está dentro do prazo
    try:
        email = serializer.loads(token, max_age=TOKEN_MAX_AGE)
    except SignatureExpired:
        return mensagem("Link expirado",
                        "Este link já passou do prazo de validade. Faz um novo registo.",
                        400, "erro", url_for("registo"), "Criar conta")
    except BadSignature:
        return mensagem("Link inválido", "Este link de confirmação não é válido.",
                        400, "erro", url_for("registo"), "Criar conta")

    limparContasExpiradas()

    #"confirmado = 0" faz com que o link só funcione uma vez
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE utilizadores SET confirmado = 1 WHERE email = %s AND confirmado = 0",
                (email,)
            )
            alterou = cursor.rowcount == 1
        connection.commit()

    if alterou:
        return mensagem("Conta confirmada", "Já podes iniciar sessão.", tipo="ok",
                        link=url_for("login"), textoLink="Iniciar sessão")

    utilizador = obterUtilizadorPorEmail(email)
    if utilizador and utilizador["confirmado"]:
        return mensagem("Link já utilizado",
                        "Esta conta já foi confirmada. Podes iniciar sessão.", 400, "erro",
                        url_for("login"), "Iniciar sessão")

    return mensagem("Conta expirada",
                    "A conta não foi confirmada a tempo e foi removida. Faz um novo registo.",
                    400, "erro", url_for("registo"), "Criar conta")

#
# Login e logout
#
@app.route('/login', methods=['GET', 'POST'])
def login():
    logging.debug("Route /login called...")

    destino = request.values.get("next", "")

    if "user_id" in session:
        return redirect(destinoSeguro(destino))

    if request.method == "GET":
        return render_template("LoginT.html", regexes=REGEXES, dados={}, erro=None, next=destino)

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not valida(email, REGEX_EMAIL) or not password:
        return render_template("LoginT.html", regexes=REGEXES, dados={"email": email},
                               erro="Indica o e-mail e a palavra-passe.", next=destino), 400

    limparContasExpiradas()
    utilizador = obterUtilizadorPorEmail(email)

    #A palavra-passe está guardada como hash, por isso compara-se com check_password_hash
    if not utilizador or not check_password_hash(utilizador["password_hash"], password):
        return render_template("LoginT.html", regexes=REGEXES, dados={"email": email},
                               erro="E-mail ou palavra-passe incorretos.", next=destino), 401

    if not utilizador["confirmado"]:
        return render_template("LoginT.html", regexes=REGEXES, dados={"email": email},
                               erro="Ainda não confirmaste a conta. Abre o link que enviámos para o teu e-mail.",
                               next=destino), 403

    #Guarda na sessão quem está autenticado
    session.clear()
    session["user_id"] = utilizador["id"]
    session["user_nome"] = utilizador["nome"]
    session["perfil"] = utilizador["perfil"]
    return redirect(destinoSeguro(destino))

@app.route('/logout', methods=['POST'])
def logout():
    logging.debug("Route /logout called...")

    session.clear()
    return redirect(url_for("login"))

#
# Rotas gerais
#
@app.route('/')
def getRoot():
    logging.debug("Route / called...")
    return redirect(url_for("listaMestrados"))

@app.route('/favicon.ico')
def getFavicon():
    logging.debug("Route /favicon.ico called...")
    return send_file("./static/images/favicon.ico", as_attachment=True, max_age=1)


#Diz se o utilizador tem um dos perfis indicados (o administrador tem acesso a tudo)
def temPerfil(*perfis):
    perfil = session.get("perfil")
    return perfil == "administrador" or perfil in perfis

#Mensagem usada quando o utilizador não tem o perfil necessário para abrir a página
def acessoNegado():
    return mensagem("Acesso negado", "Não tens permissão para abrir esta página.",
                    403, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

#
# Rotas protegidas: só funcionam com sessão iniciada
#
@app.route('/listaMestrados', methods=['GET'])
def listaMestrados():
    logging.debug("Route /listaMestrados called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    return render_template("ListaMestradosT.html")

#Devolve os mestrados em JSON, para a página os pedir com AJAX
@app.route('/listaMestradosRaw', methods=['GET'])
def listaMestradosRaw():
    logging.debug("Route /listaMestradosRaw called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    return jsonify(listarMestrados(session["user_id"]))

@app.route('/detalheMestrado', methods=['GET'])
def detalheMestrado():
    logging.debug("Route /detalheMestrado called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    id = request.args.get("id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    return paginaMestrado(mestrado, {}, [], 200)

#Mostra o mestrado e, se o utilizador puder candidatar-se, o formulário da candidatura
def paginaMestrado(mestrado, dados, erros, codigo):
    candidatura = obterCandidaturaDoUtilizador(session["user_id"], mestrado["id"])

    return render_template("DetalheMestradoT.html", mestrado=mestrado, candidatura=candidatura,
                           estados=ESTADOS, regexes=REGEXES, dados=dados, erros=erros,
                           pode_candidatar=temPerfil("candidato"), pode_avaliar=temPerfil("juri")), codigo

@app.route('/candidatar', methods=['POST'])
def candidatar():
    logging.debug("Route /candidatar called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    id = request.form.get("mestrado_id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    #Só se pode ter uma candidatura por mestrado
    if obterCandidaturaDoUtilizador(session["user_id"], mestrado["id"]):
        return mensagem("Já tens uma candidatura", "Já te candidataste a este mestrado.",
                        409, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    dados = {}
    for campo in ["nif", "telefone"]:
        dados[campo] = request.form.get(campo, "").strip()
    foto = request.files.get("foto")
    documento = request.files.get("documento")

    erros = validarCandidatura(dados, foto, documento, True)
    if erros:
        return paginaMestrado(mestrado, dados, erros, 400)

    #A foto (se existir) é guardada com o número do utilizador e do mestrado como nome
    nomeFoto = None
    if foto and foto.filename:
        extensao = os.path.splitext(foto.filename)[1].lower()
        nomeFoto = str(session["user_id"]) + "_" + str(mestrado["id"]) + extensao
        os.makedirs(PASTA_FOTOS, exist_ok=True)
        foto.save(os.path.join(PASTA_FOTOS, nomeFoto))

    #O documento é guardado com o número do utilizador e do mestrado como nome
    nomeDocumento = str(session["user_id"]) + "_" + str(mestrado["id"]) + ".pdf"
    os.makedirs(PASTA_DOCUMENTOS, exist_ok=True)
    documento.save(os.path.join(PASTA_DOCUMENTOS, nomeDocumento))

    candidatura = {
        "utilizador_id": session["user_id"],
        "mestrado_id": mestrado["id"],
        "nif": dados["nif"],
        "telefone": dados["telefone"],
        "foto_perfil": nomeFoto,
        "documento": nomeDocumento
    }
    numero = guardarCandidatura(candidatura)

    return redirect(url_for("verCandidatura", numero=numero))

@app.route('/minhasCandidaturas', methods=['GET'])
def minhasCandidaturas():
    logging.debug("Route /minhasCandidaturas called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    return render_template("MinhasCandidaturasT.html", candidaturas=listarMinhasCandidaturas(session["user_id"]),
                           estados=ESTADOS)

@app.route('/verCandidatura', methods=['GET'])
def verCandidatura():
    logging.debug("Route /verCandidatura called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    numero = request.args.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura:
        return mensagem("Candidatura não encontrada", "Não existe nenhuma candidatura com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    #O candidato só pode ver as suas candidaturas; o júri pode ver todas
    if candidatura["utilizador_id"] != session["user_id"] and not temPerfil("juri"):
        return acessoNegado()

    return paginaCandidatura(candidatura, [], 200)

@app.route('/verDocumento', methods=['GET'])
def verDocumento():
    logging.debug("Route /verDocumento called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    numero = request.args.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura or not candidatura["documento"]:
        return mensagem("Documento não encontrado", "Esta candidatura não tem nenhum documento.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    #O candidato só pode ver o seu documento; o júri pode ver todos
    if candidatura["utilizador_id"] != session["user_id"] and not temPerfil("juri"):
        return acessoNegado()

    caminho = os.path.join(PASTA_DOCUMENTOS, candidatura["documento"])
    if not os.path.exists(caminho):
        return mensagem("Documento não encontrado", "O ficheiro do documento não existe no servidor.",
                        404, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    return send_file(os.path.abspath(caminho), mimetype="application/pdf")

#Mostra a candidatura e, para o júri, o formulário com os estados para onde ela pode passar
def paginaCandidatura(candidatura, erros, codigo):
    opcoes = []
    if temPerfil("juri"):
        opcoes = TRANSICOES.get(candidatura["estado"], [])

    #O candidato pode eliminar a sua candidatura enquanto o estado o permitir
    pode_eliminar = candidatura["utilizador_id"] == session["user_id"] and candidatura["estado"] in ESTADOS_ELIMINAVEIS

    #O candidato só pode editar a candidatura enquanto ela ainda não está em avaliação
    pode_editar = candidatura["utilizador_id"] == session["user_id"] and candidatura["estado"] in ESTADOS_EDITAVEIS

    return render_template("CandidaturaT.html", candidatura=candidatura, estados=ESTADOS,
                           opcoes=opcoes, erros=erros, regexes=REGEXES,
                           vagas_cheias=candidatura["aceites"] >= candidatura["vagas"],
                           pode_eliminar=pode_eliminar, pode_editar=pode_editar,
                           justificacao=obterJustificacao(candidatura["numero"]),
                           historico=listarDecisoes(candidatura["numero"]), mostra_autor=temPerfil("juri"),
                           max_justificacao=MAX_JUSTIFICACAO), codigo

@app.route('/decidirCandidatura', methods=['POST'])
def decidirCandidatura():
    logging.debug("Route /decidirCandidatura called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("juri"):
        return acessoNegado()

    numero = request.form.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura:
        return mensagem("Candidatura não encontrada", "Não existe nenhuma candidatura com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    novoEstado = request.form.get("estado", "")
    pontuacao = request.form.get("pontuacao", "").strip()
    justificacao = request.form.get("justificacao", "").strip()
    erros = []

    #O estado novo tem de ser um dos que a tabela de transições permite
    if novoEstado not in TRANSICOES.get(candidatura["estado"], []):
        erros.append("Não é possível passar esta candidatura para esse estado.")

    #Para decidir (aceitar, lista de espera ou rejeitar) é preciso uma pontuação entre 0 e 20
    pontuacaoFinal = candidatura["pontuacao"]
    if novoEstado in ["aceite", "rejeitada"]:
        if valida(pontuacao, REGEX_PONTUACAO):
            pontuacaoFinal = float(pontuacao.replace(",", "."))
        else:
            erros.append("Pontuação: indica um valor entre 0 e 20.")

    #Não se pode aceitar mais candidatos do que as vagas do mestrado
    if novoEstado == "aceite" and candidatura["aceites"] >= candidatura["vagas"]:
        erros.append("Todas as vagas deste mestrado já estão preenchidas.")

    #Para aceitar ou rejeitar é preciso justificar a decisão
    if novoEstado in ["aceite", "rejeitada"] and not justificacao:
        erros.append("Justificação: indica o motivo da decisão.")
    if len(justificacao) > MAX_JUSTIFICACAO:
        erros.append(f"Justificação: no máximo {MAX_JUSTIFICACAO} caracteres.")

    if erros:
        return paginaCandidatura(candidatura, erros, 400)

    atualizarEstado(candidatura["numero"], candidatura["estado"], novoEstado, pontuacaoFinal,
                    session["user_id"], justificacao or None)
    return redirect(url_for("verCandidatura", numero=candidatura["numero"]))

@app.route('/eliminarCandidatura', methods=['POST'])
def eliminarCandidatura():
    logging.debug("Route /eliminarCandidatura called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    numero = request.form.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura:
        return mensagem("Candidatura não encontrada", "Não existe nenhuma candidatura com esse número.",
                        404, "erro", url_for("minhasCandidaturas"), "Voltar às minhas candidaturas")

    #Só se pode eliminar as próprias candidaturas
    if candidatura["utilizador_id"] != session["user_id"]:
        return acessoNegado()

    #Só se pode eliminar enquanto o estado o permitir
    if candidatura["estado"] not in ESTADOS_ELIMINAVEIS:
        return mensagem("Não é possível eliminar", "Esta candidatura já foi decidida e não pode ser eliminada.",
                        409, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    apagarCandidatura(candidatura["numero"], session["user_id"])

    #Apaga também a fotografia da candidatura, se existir
    if candidatura["foto_perfil"]:
        caminhoFoto = os.path.join(PASTA_FOTOS, candidatura["foto_perfil"])
        if os.path.exists(caminhoFoto):
            os.remove(caminhoFoto)

    #Apaga também o documento, se existir
    if candidatura["documento"]:
        caminhoDocumento = os.path.join(PASTA_DOCUMENTOS, candidatura["documento"])
        if os.path.exists(caminhoDocumento):
            os.remove(caminhoDocumento)

    return redirect(url_for("minhasCandidaturas"))

@app.route('/formEditaCandidatura', methods=['GET'])
def formEditaCandidatura():
    logging.debug("Route /formEditaCandidatura called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    numero = request.args.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura:
        return mensagem("Candidatura não encontrada", "Não existe nenhuma candidatura com esse número.",
                        404, "erro", url_for("minhasCandidaturas"), "Voltar às minhas candidaturas")

    #Só se pode editar as próprias candidaturas
    if candidatura["utilizador_id"] != session["user_id"]:
        return acessoNegado()

    #Só se pode editar enquanto o estado o permitir
    if candidatura["estado"] not in ESTADOS_EDITAVEIS:
        return mensagem("Não é possível editar", "Só se pode editar uma candidatura que ainda não está em avaliação.",
                        409, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    dados = {"nif": candidatura["nif"], "telefone": candidatura["telefone"]}
    return render_template("FormEditaCandidaturaT.html", candidatura=candidatura, regexes=REGEXES, dados=dados, erros=[])

@app.route('/editaCandidatura', methods=['POST'])
def editaCandidatura():
    logging.debug("Route /editaCandidatura called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    numero = request.form.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura:
        return mensagem("Candidatura não encontrada", "Não existe nenhuma candidatura com esse número.",
                        404, "erro", url_for("minhasCandidaturas"), "Voltar às minhas candidaturas")

    if candidatura["utilizador_id"] != session["user_id"]:
        return acessoNegado()

    if candidatura["estado"] not in ESTADOS_EDITAVEIS:
        return mensagem("Não é possível editar", "Só se pode editar uma candidatura que ainda não está em avaliação.",
                        409, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    dados = {}
    for campo in ["nif", "telefone"]:
        dados[campo] = request.form.get(campo, "").strip()
    foto = request.files.get("foto")
    documento = request.files.get("documento")

    erros = validarCandidatura(dados, foto, documento, False)
    if erros:
        return render_template("FormEditaCandidaturaT.html", candidatura=candidatura, regexes=REGEXES,
                               dados=dados, erros=erros), 400

    #Se não vier uma foto nova, mantém-se a que já estava
    nomeFoto = candidatura["foto_perfil"]
    if foto and foto.filename:
        extensao = os.path.splitext(foto.filename)[1].lower()
        nomeFoto = str(session["user_id"]) + "_" + str(candidatura["mestrado_id"]) + extensao
        os.makedirs(PASTA_FOTOS, exist_ok=True)
        foto.save(os.path.join(PASTA_FOTOS, nomeFoto))

        #Se a foto antiga tinha outra extensão, apaga-se
        if candidatura["foto_perfil"] and candidatura["foto_perfil"] != nomeFoto:
            caminhoAntigo = os.path.join(PASTA_FOTOS, candidatura["foto_perfil"])
            if os.path.exists(caminhoAntigo):
                os.remove(caminhoAntigo)

    #Se não vier um documento novo, mantém-se o que já estava
    nomeDocumento = candidatura["documento"]
    if documento and documento.filename:
        nomeDocumento = str(session["user_id"]) + "_" + str(candidatura["mestrado_id"]) + ".pdf"
        os.makedirs(PASTA_DOCUMENTOS, exist_ok=True)
        documento.save(os.path.join(PASTA_DOCUMENTOS, nomeDocumento))

    atualizarCandidatura(candidatura["numero"], dados["nif"], dados["telefone"], nomeFoto, nomeDocumento)

    return redirect(url_for("verCandidatura", numero=candidatura["numero"]))

@app.route('/candidaturasMestrado', methods=['GET'])
def candidaturasMestrado():
    logging.debug("Route /candidaturasMestrado called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("juri"):
        return acessoNegado()

    id = request.args.get("id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    return render_template("CandidaturasMestradoT.html", mestrado=mestrado, estados=ESTADOS,
                           candidaturas=listarCandidaturasDoMestrado(mestrado["id"]))

@app.route('/seriacaoMestrado', methods=['GET'])
def seriacaoMestrado():
    logging.debug("Route /seriacaoMestrado called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("juri"):
        return acessoNegado()

    id = request.args.get("id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    return render_template("SeriacaoMestradoT.html", mestrado=mestrado, estados=ESTADOS,
                           candidaturas=listarSeriacao(mestrado["id"]))

#Só o administrador pode criar mestrados (temPerfil sem perfis deixa passar apenas o administrador)
@app.route('/formCriaMestrado', methods=['GET'])
def formCriaMestrado():
    logging.debug("Route /formCriaMestrado called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil():
        return acessoNegado()

    return render_template("FormCriaMestradoT.html", regexes=REGEXES, dados={}, erros=[])

@app.route('/criaMestrado', methods=['POST'])
def criaMestrado():
    logging.debug("Route /criaMestrado called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil():
        return acessoNegado()

    dados = {}
    for campo in ["nome", "descricao", "ano_letivo", "vagas"]:
        dados[campo] = request.form.get(campo, "").strip()

    erros = validarMestrado(dados)
    if not erros and existeMestrado(dados["nome"], dados["ano_letivo"]):
        erros.append("Já existe um mestrado com esse nome e esse ano letivo.")

    if erros:
        return render_template("FormCriaMestradoT.html", regexes=REGEXES, dados=dados, erros=erros), 400

    mestrado = {
        "nome": dados["nome"],
        "descricao": dados["descricao"],
        "ano_letivo": dados["ano_letivo"],
        "vagas": int(dados["vagas"])
    }
    id = guardarMestrado(mestrado)

    return redirect(url_for("detalheMestrado", id=id))

def listarUtilizadores(ordem):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            if ordem == "id":
                cursor.execute("SELECT id, nome, email, perfil FROM utilizadores ORDER BY id")
            else:
                cursor.execute("SELECT id, nome, email, perfil FROM utilizadores ORDER BY nome, id")
            return cursor.fetchall()

def atualizarPerfil(id, perfil):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute("UPDATE utilizadores SET perfil = %s WHERE id = %s", (perfil, id))
        connection.commit()

@app.route('/atribuirPerfil', methods=['POST'])
def atribuirPerfil():
    logging.debug("Route /atribuirPerfil called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil():
        return acessoNegado()

    id = request.form.get("id", "")
    perfil = request.form.get("perfil", "")

    if not valida(id, REGEX_NUMERO) or perfil not in PERFIS:
        return mensagem("Dados inválidos", "O utilizador ou o perfil indicados não são válidos.",
                        400, "erro", url_for("listaUtilizadores"), "Voltar aos utilizadores")

    #O administrador não pode mudar o próprio perfil, senão perdia o acesso
    if int(id) == session["user_id"]:
        return mensagem("Não é possível alterar", "Não podes alterar o teu próprio perfil.",
                        400, "erro", url_for("listaUtilizadores"), "Voltar aos utilizadores")

    atualizarPerfil(int(id), perfil)

    return redirect(url_for("listaUtilizadores"))

@app.route('/listaUtilizadores', methods=['GET'])
def listaUtilizadores():
    logging.debug("Route /listaUtilizadores called...")
 
    if "user_id" not in session:
        return redirecionarParaLogin()
 
    if not temPerfil():
        return acessoNegado()
 
    #Ordena por número (id) ou por nome; qualquer outro valor ordena por nome
    ordem = request.args.get("ordem", "nome")
    if ordem != "id":
        ordem = "nome"
 
    return render_template("ListaUtilizadoresT.html", utilizadores=listarUtilizadores(ordem), ordem=ordem, perfis=PERFIS)