#
# Importar as bibliotecas necessárias
import json
import logging
import os
import re
import secrets
import shutil
import unicodedata
from datetime import date, timedelta

from flask import (Flask, jsonify, redirect, render_template, request,
                   send_file, session, url_for)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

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

#Tamanho máximo de cada documento (5 MB) e número máximo de documentos por candidatura
MAX_DOCUMENTO = 5 * 1024 * 1024
MAX_DOCUMENTOS = 10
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
REGEX_EXTENSAO_DOCUMENTO = r"^\.(pdf|jpg|jpeg|png|gif|webp)$"
REGEX_PESO = r"^(100|[1-9][0-9]?)$"
REGEX_ANO_LETIVO = r"^[0-9]{4}/[0-9]{4}$"
REGEX_VAGAS = r"^[1-9][0-9]{0,2}$"
REGEX_ANO = r"^[0-9]{4}$"
REGEX_PONTUACAO = r"^(?:20(?:[.,]0{1,2})?|1?[0-9](?:[.,][0-9]{1,2})?)$"

#Os templates recebem as expressões regulares neste dicionário
REGEXES = {
    "nome": REGEX_NOME,
    "telefone": REGEX_TELEFONE,
    "email": REGEX_EMAIL,
    "nif": REGEX_NIF,
    "password": REGEX_PASSWORD,
    "ano_letivo": REGEX_ANO_LETIVO,
    "vagas": REGEX_VAGAS,
    "ano": REGEX_ANO,
    "pontuacao": REGEX_PONTUACAO
}

#Estados de uma candidatura e o texto que se mostra ao utilizador
ESTADOS = {
    "rascunho": "Rascunho",
    "submetida": "Submetida",
    "em_avaliacao": "Em avaliação",
    "aceite": "Aceite",
    "rejeitada": "Rejeitada"
}

#Para que estados o júri pode passar uma candidatura, a partir do estado atual
TRANSICOES = {
    "submetida": ["em_avaliacao"],
    "em_avaliacao": ["aceite", "rejeitada"],
    #Uma decisão já tomada pode ser alterada (ou só a pontuação), sempre com justificação
    "aceite": ["aceite", "rejeitada"],
    "rejeitada": ["rejeitada", "aceite"]
}

#Estados em que o candidato pode eliminar a sua candidatura (depois de aceite ou rejeitada já não)
ESTADOS_ELIMINAVEIS = ["rascunho", "submetida", "em_avaliacao"]

#Estados em que o candidato ainda pode editar a candidatura
ESTADOS_EDITAVEIS = ["rascunho", "submetida"]

#Estados da candidatura em que já há uma decisão, por isso o candidato pode reclamar
ESTADOS_DECIDIDOS = ["aceite", "rejeitada"]

#Estados de uma reclamação e o texto que se mostra; as pendentes ainda não têm resposta
ESTADOS_RECLAMACAO = {
    "submetida": "Submetida",
    "em_analise": "Em análise",
    "deferida": "Deferida",
    "indeferida": "Indeferida"
}
ESTADOS_RECLAMACAO_PENDENTES = ["submetida", "em_analise"]

#Dias que o candidato tem para reclamar depois da decisão e a partir de quantos se mostra o alerta
PRAZO_RECLAMACAO = 10
DIAS_ALERTA = 3

#Número máximo de caracteres da reclamação e da resposta
MAX_RECLAMACAO = 1000

#Número máximo de critérios de avaliação de um mestrado
MAX_CRITERIOS = 6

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
#O browser não envia a sessão em formulários vindos de outros sites
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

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
#Primeiro ano do ano letivo atual: o ano letivo começa em setembro
def anoLetivoAtual():
    hoje = date.today()
    if hoje.month >= 9:
        return hoje.year
    return hoje.year - 1

def validarMestrado(dados):
    erros = []

    if not dados["nome"] or len(dados["nome"]) > 150:
        erros.append("Nome: indica um nome com até 150 caracteres.")
    if not dados["descricao"]:
        erros.append("Descrição: não pode estar vazia.")
    elif len(dados["descricao"]) > 5000:
        erros.append("Descrição: no máximo 5000 caracteres.")
    if not valida(dados["ano_letivo"], REGEX_ANO_LETIVO):
        erros.append("Ano letivo: usa o formato 2026/2027.")
    #O segundo ano tem de ser o ano a seguir ao primeiro
    elif int(dados["ano_letivo"][5:]) != int(dados["ano_letivo"][:4]) + 1:
        erros.append("Ano letivo: o segundo ano tem de ser o seguinte ao primeiro (ex.: 2026/2027).")
    elif int(dados["ano_letivo"][:4]) < anoLetivoAtual():
        atual = anoLetivoAtual()
        erros.append(f"Ano letivo: não pode ser anterior a {atual}/{atual + 1}.")
    if not valida(dados["vagas"], REGEX_VAGAS):
        erros.append("Vagas: indica um número entre 1 e 999.")

    return erros

def validarDocumentos(documentos):
    erros = []

    #Cada documento tem de ser um PDF ou uma imagem com no máximo 5 MB
    for documento in documentos:
        extensao = os.path.splitext(documento.filename)[1].lower()
        if not valida(extensao, REGEX_EXTENSAO_DOCUMENTO):
            erros.append(f"{documento.filename}: só são aceites PDF e imagens (jpg, png, gif ou webp).")
            continue
        #Para saber o tamanho: vai ao fim do ficheiro, lê a posição e volta ao início
        documento.seek(0, os.SEEK_END)
        tamanho = documento.tell()
        documento.seek(0)
        if tamanho > MAX_DOCUMENTO:
            erros.append(f"{documento.filename}: cada documento deve ter no máximo 5 MB.")

    return erros

#Nome, sobrenome e morada da candidatura; num rascunho podem ficar vazios
def validarIdentificacao(dados, rascunho):
    erros = []

    if (dados["primeiro_nome"] or not rascunho) and not valida(dados["primeiro_nome"], REGEX_NOME):
        erros.append("Nome: usa só letras, espaços, apóstrofos e hífenes.")
    if (dados["sobrenome"] or not rascunho) and not valida(dados["sobrenome"], REGEX_NOME):
        erros.append("Sobrenome: usa só letras, espaços, apóstrofos e hífenes.")
    if len(dados["primeiro_nome"]) > 100 or len(dados["sobrenome"]) > 100:
        erros.append("Nome e sobrenome: no máximo 100 caracteres cada.")
    if not dados["morada"] and not rascunho:
        erros.append("Morada: não pode estar vazia.")
    if len(dados["morada"]) > 200:
        erros.append("Morada: no máximo 200 caracteres.")

    return erros

def validarCandidatura(dados, documentos, rascunho=False):
    erros = []

    #Num rascunho os campos podem ficar vazios, mas o que for preenchido tem de estar certo
    if (dados["nif"] or not rascunho) and not valida(dados["nif"], REGEX_NIF):
        erros.append("NIF inválido: deve ter exatamente 9 dígitos.")
    if (dados["telefone"] or not rascunho) and not valida(dados["telefone"], REGEX_TELEFONE):
        erros.append("Telemóvel: usa o formato +351 912345678.")

    erros += validarDocumentos(documentos)

    return erros

#Os ficheiros que vieram no formulário (ignora o campo quando fica vazio)
def documentosEnviados():
    return [d for d in request.files.getlist("documentos") if d.filename]

#Nomes dos documentos de uma candidatura. A coluna "documento" guarda o nome de uma pasta;
#nas candidaturas antigas guarda o nome de um único ficheiro PDF
def listarDocumentos(candidatura):
    if not candidatura["documento"]:
        return []
    caminho = os.path.join(PASTA_DOCUMENTOS, candidatura["documento"])
    #Caso normal: é uma pasta, devolvem-se os nomes dos ficheiros lá dentro
    if os.path.isdir(caminho):
        return sorted(os.listdir(caminho))
    #Candidatura antiga: é um só ficheiro
    if os.path.isfile(caminho):
        return [candidatura["documento"]]
    return []

#Guarda os ficheiros na pasta, sem substituir outros que tenham o mesmo nome
def guardarDocumentos(pasta, documentos, prefixo=""):
    destino = os.path.join(PASTA_DOCUMENTOS, pasta)
    os.makedirs(destino, exist_ok=True)

    for documento in documentos:
        base, extensao = os.path.splitext(documento.filename)
        base = prefixo + (secure_filename(base)[:80] or "documento")
        extensao = extensao.lower()
        nome = base + extensao
        #Se já existir um ficheiro com este nome, fica nome_2, nome_3, ...
        contador = 2
        while os.path.exists(os.path.join(destino, nome)):
            nome = f"{base}_{contador}{extensao}"
            contador += 1
        documento.save(os.path.join(destino, nome))

#Devolve a pasta dos documentos de uma candidatura, criando-a se for preciso
def prepararPasta(candidatura):
    pasta = str(candidatura["utilizador_id"]) + "_" + str(candidatura["mestrado_id"])
    destino = os.path.join(PASTA_DOCUMENTOS, pasta)
    os.makedirs(destino, exist_ok=True)

    #Uma candidatura antiga tem um só ficheiro: passa-se para a pasta
    antigo = candidatura["documento"]
    if antigo and os.path.isfile(os.path.join(PASTA_DOCUMENTOS, antigo)):
        os.replace(os.path.join(PASTA_DOCUMENTOS, antigo), os.path.join(destino, antigo))

    return pasta

def validarRegisto(dados, password, confirmar):
    erros = []

    if not valida(dados["nome"], REGEX_NOME):
        erros.append("Nome inválido: usa só letras, espaços, apóstrofos e hífenes.")
    elif len(dados["nome"]) > 100:
        erros.append("Nome: no máximo 100 caracteres.")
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
                "SELECT m.id, m.nome, m.ano_letivo, m.vagas, m.candidaturas_encerradas, "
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
                "SELECT m.id, m.nome, m.descricao, m.ano_letivo, m.vagas, m.candidaturas_encerradas, "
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
                "INSERT INTO candidaturas (utilizador_id, mestrado_id, primeiro_nome, sobrenome, morada, nif, telefone, foto_perfil, documento, estado) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (candidatura["utilizador_id"], candidatura["mestrado_id"], candidatura["primeiro_nome"],
                 candidatura["sobrenome"], candidatura["morada"], candidatura["nif"],
                 candidatura["telefone"], candidatura["foto_perfil"], candidatura["documento"],
                 candidatura["estado"])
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
                "WHERE c.mestrado_id = %s AND c.estado <> 'rascunho' ORDER BY c.pontuacao DESC, c.data_submissao",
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

#Fecha o período de candidaturas de um mestrado
def encerrarPeriodo(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute("UPDATE mestrados SET candidaturas_encerradas = TRUE WHERE id = %s", (mestrado_id,))
        connection.commit()

#Candidaturas submetidas que o júri ainda não decidiu (os rascunhos não contam)
def contarPendentes(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM candidaturas WHERE mestrado_id = %s AND estado IN ('submetida', 'em_avaliacao')",
                (mestrado_id,)
            )
            return cursor.fetchone()[0]

#Os candidatos aceites, da maior para a menor pontuação; em caso de empate fica primeiro a mais antiga
def listarAceites(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT c.pontuacao, u.nome AS candidato_nome "
                "FROM candidaturas c JOIN utilizadores u ON u.id = c.utilizador_id "
                "WHERE c.mestrado_id = %s AND c.estado = 'aceite' "
                "ORDER BY c.pontuacao DESC, c.data_submissao",
                (mestrado_id,)
            )
            return cursor.fetchall()

#Devolve uma candidatura com os dados do mestrado, do candidato e das vagas ocupadas
def obterCandidatura(numero):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT c.numero, c.utilizador_id, c.mestrado_id, c.primeiro_nome, c.sobrenome, c.morada, c.nif, c.telefone, c.foto_perfil, c.documento, "
                "c.estado, c.pontuacao, c.data_submissao, "
                "m.nome AS mestrado_nome, m.ano_letivo, m.vagas, m.candidaturas_encerradas, "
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
def atualizarEstado(numero, estado_anterior, estado, pontuacao, autor_id, justificacao, notas=None):
    tipo = "admissao"
    if estado == "em_avaliacao":
        tipo = "avaliacao"
    elif estado_anterior in ESTADOS_DECIDIDOS:
        tipo = "alteracao_decisao"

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
            #Se o mestrado tem critérios, guardam-se também as notas de cada um
            if notas:
                cursor.execute("DELETE FROM notas_criterios WHERE candidatura_numero = %s", (numero,))
                for criterio_id, nota in notas.items():
                    cursor.execute(
                        "INSERT INTO notas_criterios (candidatura_numero, criterio_id, nota) VALUES (%s, %s, %s)",
                        (numero, criterio_id, nota)
                    )
        connection.commit()

#Passa a candidatura de submetida para em avaliação quando o júri a abre
def iniciarAvaliacao(numero, autor_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE candidaturas SET estado = 'em_avaliacao' WHERE numero = %s AND estado = 'submetida'",
                (numero,)
            )
            #Só se regista no histórico se o estado mudou mesmo (dois júris podem abrir ao mesmo tempo)
            if cursor.rowcount == 1:
                cursor.execute(
                    "INSERT INTO decisoes (candidatura_numero, autor_id, tipo, estado_anterior, estado_novo) "
                    "VALUES (%s, %s, 'avaliacao', 'submetida', 'em_avaliacao')",
                    (numero, autor_id)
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

#Último dia para reclamar: conta a partir da decisão mais recente do júri (None se ainda não houver)
def obterLimiteReclamacao(candidatura_numero):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT MAX(data_decisao) FROM decisoes "
                "WHERE candidatura_numero = %s AND estado_novo IN ('aceite', 'rejeitada')",
                (candidatura_numero,)
            )
            data_decisao = cursor.fetchone()[0]
    if data_decisao is None:
        return None
    return data_decisao.date() + timedelta(days=PRAZO_RECLAMACAO)

def prazoReclamacoesAberto(limite):
    return limite is not None and date.today() <= limite

#Devolve a reclamação da candidatura, ou None se não houver nenhuma
def obterReclamacao(candidatura_numero):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT r.numero, r.fundamentacao, r.estado, r.data_submissao, r.resposta, r.data_resposta, "
                "u.nome AS juri_nome "
                "FROM reclamacoes r LEFT JOIN utilizadores u ON u.id = r.juri_id "
                "WHERE r.candidatura_numero = %s",
                (candidatura_numero,)
            )
            return cursor.fetchone()

def guardarReclamacao(candidatura_numero, fundamentacao):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO reclamacoes (candidatura_numero, fundamentacao) VALUES (%s, %s)",
                (candidatura_numero, fundamentacao)
            )
        connection.commit()

def guardarResposta(candidatura_numero, estado, resposta, juri_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE reclamacoes SET estado = %s, resposta = %s, data_resposta = NOW(), juri_id = %s "
                "WHERE candidatura_numero = %s AND estado IN ('submetida', 'em_analise')",
                (estado, resposta, juri_id, candidatura_numero)
            )
        connection.commit()

#As reclamações pendentes aparecem primeiro
def listarReclamacoes():
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT r.numero, r.estado, r.data_submissao, c.numero AS candidatura_numero, "
                "u.nome AS candidato_nome, m.nome AS mestrado_nome "
                "FROM reclamacoes r "
                "JOIN candidaturas c ON c.numero = r.candidatura_numero "
                "JOIN utilizadores u ON u.id = c.utilizador_id "
                "JOIN mestrados m ON m.id = c.mestrado_id "
                "ORDER BY r.estado IN ('deferida', 'indeferida'), r.data_submissao"
            )
            return cursor.fetchall()

def listarCriterios(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT id, designacao, peso FROM criterios WHERE mestrado_id = %s ORDER BY id",
                (mestrado_id,)
            )
            return cursor.fetchall()

#Devolve as notas de uma candidatura num dicionário: número do critério -> nota
def listarNotas(candidatura_numero):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT criterio_id, nota FROM notas_criterios WHERE candidatura_numero = %s",
                (candidatura_numero,)
            )
            return {criterio_id: nota for criterio_id, nota in cursor.fetchall()}

#Depois de haver candidaturas avaliadas com os critérios, já não se podem alterar
def existemNotas(mestrado_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM notas_criterios n JOIN criterios k ON k.id = n.criterio_id "
                "WHERE k.mestrado_id = %s",
                (mestrado_id,)
            )
            return cursor.fetchone()[0] > 0

#Apaga os critérios do mestrado e guarda os novos, tudo na mesma transação
def guardarCriterios(mestrado_id, criterios):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM criterios WHERE mestrado_id = %s", (mestrado_id,))
            for criterio in criterios:
                cursor.execute(
                    "INSERT INTO criterios (mestrado_id, designacao, peso) VALUES (%s, %s, %s)",
                    (mestrado_id, criterio["designacao"], int(criterio["peso"]))
                )
        connection.commit()

#Tira os acentos e as maiúsculas, porque a base de dados também não distingue "Média" de "media"
def semAcentos(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).lower()

#As linhas sem designação e sem peso são ignoradas; a soma dos pesos tem de ser 100
def validarCriterios(linhas):
    erros = []
    designacoes = []
    soma = 0

    for linha in linhas:
        if not linha["designacao"] and not linha["peso"]:
            continue

        if not linha["designacao"] or len(linha["designacao"]) > 100:
            erros.append("Cada critério precisa de uma designação com no máximo 100 caracteres.")
        elif semAcentos(linha["designacao"]) in designacoes:
            erros.append(f"O critério {linha['designacao']} está repetido.")
        designacoes.append(semAcentos(linha["designacao"]))

        if valida(linha["peso"], REGEX_PESO):
            soma += int(linha["peso"])
        else:
            erros.append(f"{linha['designacao']}: o peso deve ser um número inteiro entre 1 e 100.")

    if not designacoes:
        erros.append("Define pelo menos um critério.")
    elif not erros and soma != 100:
        erros.append(f"A soma dos pesos tem de ser 100 (neste momento é {soma}).")

    return erros

def atualizarCandidatura(numero, nif, telefone, foto_perfil, documento):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE candidaturas SET nif = %s, telefone = %s, foto_perfil = %s, documento = %s WHERE numero = %s",
                (nif, telefone, foto_perfil, documento, numero)
            )
        connection.commit()

def atualizarIdentificacao(numero, dados):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE candidaturas SET primeiro_nome = %s, sobrenome = %s, morada = %s WHERE numero = %s",
                (dados["primeiro_nome"], dados["sobrenome"], dados["morada"], numero)
            )
        connection.commit()

#Submete um rascunho; a data de submissão passa a ser a deste momento
def submeterRascunho(numero):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE candidaturas SET estado = 'submetida', data_submissao = NOW() "
                "WHERE numero = %s AND estado = 'rascunho'",
                (numero,)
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

#
# Área do candidato: documentos pessoais e habilitações académicas
#
#Graus que o candidato pode escolher
GRAUS = ["CTeSP", "Licenciatura", "Pós-graduação", "Mestrado", "Doutoramento", "Outro"]

def listarHabilitacoes(utilizador_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT id, grau, curso, instituicao, ano_conclusao, media FROM habilitacoes "
                "WHERE utilizador_id = %s ORDER BY ano_conclusao DESC, id",
                (utilizador_id,)
            )
            return cursor.fetchall()

def guardarHabilitacao(utilizador_id, dados):
    #A média pode vir com vírgula, mas a base de dados só aceita ponto
    media = float(dados["media"].replace(",", "."))

    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO habilitacoes (utilizador_id, grau, curso, instituicao, ano_conclusao, media) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (utilizador_id, dados["grau"], dados["curso"], dados["instituicao"],
                 int(dados["ano_conclusao"]), media)
            )
        connection.commit()

#Apaga a habilitação, mas só se for deste utilizador
def apagarHabilitacao(id, utilizador_id):
    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM habilitacoes WHERE id = %s AND utilizador_id = %s", (id, utilizador_id))
        connection.commit()

#Os documentos pessoais ficam numa pasta com o número do utilizador
def pastaPerfil(utilizador_id):
    return "perfil_" + str(utilizador_id)

def listarDocumentosPerfil(utilizador_id):
    caminho = os.path.join(PASTA_DOCUMENTOS, pastaPerfil(utilizador_id))
    if os.path.isdir(caminho):
        return sorted(os.listdir(caminho))
    return []

#Devolve os dados pessoais guardados no perfil (vazios se ainda não houver)
def obterDadosPessoais(utilizador_id):
    with connectMySQL() as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                "SELECT primeiro_nome, sobrenome, morada, nif, telefone FROM perfis WHERE utilizador_id = %s",
                (utilizador_id,)
            )
            dados = cursor.fetchone()
    if dados:
        return dados
    return {"primeiro_nome": "", "sobrenome": "", "morada": "", "nif": "", "telefone": ""}

#Cria a linha do perfil ou, se já existir, atualiza-a. O nome da conta também é atualizado
def guardarDadosPessoais(utilizador_id, dados):
    nome_completo = dados["primeiro_nome"] + " " + dados["sobrenome"]
    valores = (dados["primeiro_nome"], dados["sobrenome"], dados["morada"], dados["nif"], dados["telefone"])

    with connectMySQL() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO perfis (utilizador_id, primeiro_nome, sobrenome, morada, nif, telefone) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE primeiro_nome = %s, sobrenome = %s, morada = %s, nif = %s, telefone = %s",
                (utilizador_id,) + valores + valores
            )
            cursor.execute("UPDATE utilizadores SET nome = %s WHERE id = %s", (nome_completo, utilizador_id))
        connection.commit()

def validarDadosPessoais(dados):
    erros = []

    if not valida(dados["primeiro_nome"], REGEX_NOME):
        erros.append("Nome: usa só letras, espaços, apóstrofos e hífenes.")
    if not valida(dados["sobrenome"], REGEX_NOME):
        erros.append("Sobrenome: usa só letras, espaços, apóstrofos e hífenes.")
    if len(dados["primeiro_nome"] + " " + dados["sobrenome"]) > 100:
        erros.append("O nome e o sobrenome juntos só podem ter 100 caracteres.")
    if len(dados["morada"]) > 200:
        erros.append("Morada: no máximo 200 caracteres.")

    #O NIF e o telemóvel podem ficar vazios, mas o que for preenchido tem de estar certo
    erros += validarCandidatura(dados, [], True)

    return erros

#Os documentos do perfil que o candidato marcou no formulário
def documentosEscolhidos():
    existentes = listarDocumentosPerfil(session["user_id"])
    escolhidos = []
    for nome in request.form.getlist("do_perfil"):
        if nome in existentes and nome not in escolhidos:
            escolhidos.append(nome)
    return escolhidos

#Copia os documentos do perfil para a pasta da candidatura, assim o júri vê o que foi enviado
def copiarDocumentosPerfil(pasta, nomes):
    destino = os.path.join(PASTA_DOCUMENTOS, pasta)
    os.makedirs(destino, exist_ok=True)

    for nome in nomes:
        origem = os.path.join(PASTA_DOCUMENTOS, pastaPerfil(session["user_id"]), nome)
        shutil.copy(origem, os.path.join(destino, nome))

def validarHabilitacao(dados):
    erros = []

    if dados["grau"] not in GRAUS:
        erros.append("Grau: escolhe uma das opções.")
    if not dados["curso"] or len(dados["curso"]) > 150:
        erros.append("Curso: preenche com até 150 caracteres.")
    if not dados["instituicao"] or len(dados["instituicao"]) > 150:
        erros.append("Instituição: preenche com até 150 caracteres.")
    if not valida(dados["ano_conclusao"], REGEX_ANO):
        erros.append("Ano de conclusão: indica um ano com 4 dígitos.")
    elif int(dados["ano_conclusao"]) < 1950 or int(dados["ano_conclusao"]) > date.today().year:
        erros.append("Ano de conclusão: indica um ano entre 1950 e o atual.")
    if not valida(dados["media"], REGEX_PONTUACAO):
        erros.append("Média: indica um valor entre 0 e 20.")

    return erros

#Com candidaturas em avaliação ou já decididas não se removem habilitações, porque o júri pode as ter usado
def perfilBloqueado(utilizador_id):
    for candidatura in listarMinhasCandidaturas(utilizador_id):
        if candidatura["estado"] in ["em_avaliacao", "aceite", "rejeitada"]:
            return True
    return False

def temCandidaturaSubmetida(utilizador_id):
    for candidatura in listarMinhasCandidaturas(utilizador_id):
        if candidatura["estado"] == "submetida":
            return True
    return False

#Se o perfil ainda não tem nome, separa-se o nome da conta no primeiro espaço
def preencherNome(pessoais):
    if not pessoais["primeiro_nome"]:
        partes = session["user_nome"].split(" ", 1)
        pessoais["primeiro_nome"] = partes[0]
        if len(partes) > 1:
            pessoais["sobrenome"] = partes[1]

#Mensagens que confirmam o que foi feito: secção onde aparecem e texto
AVISOS_PERFIL = {
    "dados": ("dados", "Dados pessoais guardados."),
    "habilitacao": ("habilitacoes", "Habilitação adicionada."),
    "habilitacao_removida": ("habilitacoes", "Habilitação removida."),
    "documentos": ("documentos-perfil", "Documentos enviados."),
    "documento_removido": ("documentos-perfil", "Documento removido.")
}

#Volta à área do candidato, na secção certa, com a mensagem de confirmação
def voltarAoPerfil(aviso):
    return redirect(url_for("perfilCandidato", guardado=aviso, _anchor=AVISOS_PERFIL[aviso][0]))

#Mostra a área do candidato
def paginaPerfil(dados, erros, codigo, pessoais=None):
    #Se não vieram dados do formulário, mostram-se os que estão guardados
    if pessoais is None:
        pessoais = obterDadosPessoais(session["user_id"])
        preencherNome(pessoais)

    return render_template("PerfilT.html", dados=dados, erros=erros, graus=GRAUS, regexes=REGEXES,
                           pessoais=pessoais,
                           aviso=AVISOS_PERFIL.get(request.args.get("guardado")),
                           habilitacoes=listarHabilitacoes(session["user_id"]),
                           documentos=listarDocumentosPerfil(session["user_id"]),
                           bloqueado=perfilBloqueado(session["user_id"])), codigo

@app.route('/perfil', methods=['GET'])
def perfilCandidato():
    logging.debug("Route /perfil called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    return paginaPerfil({}, [], 200)

@app.route('/guardarDadosPessoais', methods=['POST'])
def guardarDados():
    logging.debug("Route /guardarDadosPessoais called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    pessoais = {}
    for campo in ["primeiro_nome", "sobrenome", "morada", "nif", "telefone"]:
        pessoais[campo] = request.form.get(campo, "").strip()

    erros = validarDadosPessoais(pessoais)
    if erros:
        return paginaPerfil({}, erros, 400, pessoais)

    guardarDadosPessoais(session["user_id"], pessoais)
    #O nome que aparece no topo também muda
    session["user_nome"] = pessoais["primeiro_nome"] + " " + pessoais["sobrenome"]

    return voltarAoPerfil("dados")

@app.route('/juntarDocumentosPerfil', methods=['POST'])
def juntarDocumentosPerfil():
    logging.debug("Route /juntarDocumentosPerfil called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    documentos = documentosEnviados()
    atuais = listarDocumentosPerfil(session["user_id"])

    erros = validarDocumentos(documentos)
    if not documentos:
        erros.append("Documentos: escolhe pelo menos um ficheiro.")
    elif len(atuais) + len(documentos) > MAX_DOCUMENTOS:
        erros.append(f"Podes ter no máximo {MAX_DOCUMENTOS} documentos.")
    if erros:
        return paginaPerfil({}, erros, 400)

    guardarDocumentos(pastaPerfil(session["user_id"]), documentos)

    return voltarAoPerfil("documentos")

@app.route('/removerDocumentoPerfil', methods=['POST'])
def removerDocumentoPerfil():
    logging.debug("Route /removerDocumentoPerfil called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    #Só se apagam ficheiros que estão mesmo na pasta deste utilizador
    nome = request.form.get("nome", "")
    if nome in listarDocumentosPerfil(session["user_id"]):
        os.remove(os.path.join(PASTA_DOCUMENTOS, pastaPerfil(session["user_id"]), nome))

    return voltarAoPerfil("documento_removido")

@app.route('/juntarHabilitacao', methods=['POST'])
def juntarHabilitacao():
    logging.debug("Route /juntarHabilitacao called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    dados = {}
    for campo in ["grau", "curso", "instituicao", "ano_conclusao", "media"]:
        dados[campo] = request.form.get(campo, "").strip()

    erros = validarHabilitacao(dados)
    if erros:
        return paginaPerfil(dados, erros, 400)

    guardarHabilitacao(session["user_id"], dados)

    return voltarAoPerfil("habilitacao")

@app.route('/removerHabilitacao', methods=['POST'])
def removerHabilitacao():
    logging.debug("Route /removerHabilitacao called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("candidato"):
        return acessoNegado()

    if perfilBloqueado(session["user_id"]):
        return paginaPerfil({}, ["Já tens candidaturas em avaliação ou decididas: não podes remover habilitações."], 409)

    #Uma candidatura submetida precisa de ter sempre pelo menos uma habilitação
    if temCandidaturaSubmetida(session["user_id"]) and len(listarHabilitacoes(session["user_id"])) <= 1:
        return paginaPerfil({}, ["Tens uma candidatura submetida: precisas de manter pelo menos uma habilitação."], 409)

    id = request.form.get("id", "")
    if valida(id, REGEX_NUMERO):
        apagarHabilitacao(int(id), session["user_id"])

    return voltarAoPerfil("habilitacao_removida")

#Cada candidato só vê os documentos do seu perfil; o júri vê as cópias que vão nas candidaturas
@app.route('/verDocumentoPerfil', methods=['GET'])
def verDocumentoPerfil():
    logging.debug("Route /verDocumentoPerfil called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    nome = request.args.get("nome", "")
    if nome not in listarDocumentosPerfil(session["user_id"]):
        return mensagem("Documento não encontrado", "O ficheiro do documento não existe no servidor.",
                        404, "erro", url_for("perfilCandidato"), "Voltar à minha área")

    caminho = os.path.join(PASTA_DOCUMENTOS, pastaPerfil(session["user_id"]), nome)
    return send_file(os.path.abspath(caminho))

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

    #Os campos da candidatura começam preenchidos com os dados do perfil
    dados = obterDadosPessoais(session["user_id"])
    preencherNome(dados)
    return paginaMestrado(mestrado, dados, [], 200)

#Mostra o mestrado e, se o utilizador puder candidatar-se, o formulário da candidatura
def paginaMestrado(mestrado, dados, erros, codigo, escolhidos=None):
    candidatura = obterCandidaturaDoUtilizador(session["user_id"], mestrado["id"])

    documentos_perfil = listarDocumentosPerfil(session["user_id"])
    #Na primeira vez vêm todos marcados
    if escolhidos is None:
        escolhidos = documentos_perfil

    #Serve para destacar os campos que vieram do perfil
    perfil = obterDadosPessoais(session["user_id"])
    preencherNome(perfil)

    return render_template("DetalheMestradoT.html", mestrado=mestrado, perfil=perfil,
                           habilitacoes=listarHabilitacoes(session["user_id"]),
                           documentos_perfil=documentos_perfil, escolhidos=escolhidos, candidatura=candidatura,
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

    if mestrado["candidaturas_encerradas"]:
        return mensagem("Candidaturas encerradas", "O período de candidaturas deste mestrado já terminou.",
                        409, "erro", url_for("detalheMestrado", id=mestrado["id"]), "Voltar ao mestrado")

    #Só se pode ter uma candidatura por mestrado
    if obterCandidaturaDoUtilizador(session["user_id"], mestrado["id"]):
        return mensagem("Já tens uma candidatura", "Já te candidataste a este mestrado.",
                        409, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    dados = {}
    for campo in ["primeiro_nome", "sobrenome", "morada", "nif", "telefone"]:
        dados[campo] = request.form.get(campo, "").strip()
    documentos = documentosEnviados()
    escolhidos = documentosEscolhidos()

    #O botão "Guardar rascunho" permite acabar a candidatura mais tarde
    rascunho = request.form.get("acao") == "rascunho"

    erros = validarIdentificacao(dados, rascunho) + validarCandidatura(dados, documentos, rascunho)
    #Para submeter é preciso pelo menos um documento; um rascunho pode ficar sem nenhum
    if not rascunho and not documentos and not escolhidos:
        erros.append("Documentos: junta pelo menos um documento.")
    if not rascunho and not listarHabilitacoes(session["user_id"]):
        erros.append("Habilitações: adiciona pelo menos uma na tua área pessoal (clica no teu nome).")
    if len(documentos) + len(escolhidos) > MAX_DOCUMENTOS:
        erros.append(f"Podes juntar no máximo {MAX_DOCUMENTOS} documentos.")
    if erros:
        return paginaMestrado(mestrado, dados, erros, 400, escolhidos)

    #Os documentos ficam numa pasta com o número do utilizador e do mestrado como nome
    pasta = str(session["user_id"]) + "_" + str(mestrado["id"])
    shutil.rmtree(os.path.join(PASTA_DOCUMENTOS, pasta), ignore_errors=True)
    #Primeiro as cópias do perfil; os ficheiros novos com o mesmo nome ficam nome_2
    copiarDocumentosPerfil(pasta, escolhidos)
    guardarDocumentos(pasta, documentos)

    candidatura = {
        "utilizador_id": session["user_id"],
        "mestrado_id": mestrado["id"],
        "primeiro_nome": dados["primeiro_nome"],
        "sobrenome": dados["sobrenome"],
        "morada": dados["morada"],
        "nif": dados["nif"],
        "telefone": dados["telefone"],
        "foto_perfil": None,
        "documento": pasta,
        "estado": "rascunho" if rascunho else "submetida"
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

    #Um rascunho ainda não foi submetido: só o próprio candidato o pode ver
    if candidatura["estado"] == "rascunho" and candidatura["utilizador_id"] != session["user_id"]:
        return acessoNegado()

    #Quando o júri abre uma candidatura submetida (que não é a sua), ela passa para em avaliação
    if (temPerfil("juri") and candidatura["estado"] == "submetida"
            and candidatura["utilizador_id"] != session["user_id"]):
        iniciarAvaliacao(candidatura["numero"], session["user_id"])
        candidatura = obterCandidatura(candidatura["numero"])

    return paginaCandidatura(candidatura, [], 200)

@app.route('/apresentarReclamacao', methods=['POST'])
def apresentarReclamacao():
    logging.debug("Route /apresentarReclamacao called...")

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

    #Só se pode reclamar das próprias candidaturas
    if candidatura["utilizador_id"] != session["user_id"]:
        return acessoNegado()

    fundamentacao = request.form.get("fundamentacao", "").strip()
    erros = []

    if candidatura["estado"] not in ESTADOS_DECIDIDOS:
        erros.append("Só podes reclamar depois de a candidatura ter uma decisão.")
    if not prazoReclamacoesAberto(obterLimiteReclamacao(candidatura["numero"])):
        erros.append("O prazo para apresentar a reclamação já terminou.")
    if obterReclamacao(candidatura["numero"]):
        erros.append("Esta candidatura já tem uma reclamação.")
    if not fundamentacao:
        erros.append("Fundamentação: explica o motivo da reclamação.")
    elif len(fundamentacao) > MAX_RECLAMACAO:
        erros.append(f"Fundamentação: no máximo {MAX_RECLAMACAO} caracteres.")

    #Os documentos são opcionais
    documentos = documentosEnviados()
    erros += validarDocumentos(documentos)
    if len(documentos) > MAX_DOCUMENTOS:
        erros.append(f"Podes juntar no máximo {MAX_DOCUMENTOS} documentos.")

    if erros:
        return paginaCandidatura(candidatura, erros, 400)

    guardarReclamacao(candidatura["numero"], fundamentacao)

    #Ficam com os outros documentos da candidatura, com "reclamacao_" no início do nome
    if documentos:
        pasta = prepararPasta(candidatura)
        guardarDocumentos(pasta, documentos, "reclamacao_")
        atualizarCandidatura(candidatura["numero"], candidatura["nif"], candidatura["telefone"],
                             candidatura["foto_perfil"], pasta)

    return redirect(url_for("verCandidatura", numero=candidatura["numero"]))

@app.route('/responderReclamacao', methods=['POST'])
def responderReclamacao():
    logging.debug("Route /responderReclamacao called...")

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
                        404, "erro", url_for("listaReclamacoes"), "Voltar às reclamações")

    estado = request.form.get("estado", "")
    resposta = request.form.get("resposta", "").strip()
    erros = []

    #Um administrador que também se candidatou não pode avaliar a própria candidatura
    if candidatura["utilizador_id"] == session["user_id"]:
        return mensagem("Não é possível", "Não podes avaliar a tua própria candidatura.",
                        403, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    reclamacao = obterReclamacao(candidatura["numero"])
    if not reclamacao or reclamacao["estado"] not in ESTADOS_RECLAMACAO_PENDENTES:
        erros.append("Não há nenhuma reclamação pendente nesta candidatura.")
    if estado not in ["deferida", "indeferida"]:
        erros.append("Decisão: escolhe deferida ou indeferida.")
    if not resposta:
        erros.append("Resposta: escreve a resposta à reclamação.")
    elif len(resposta) > MAX_RECLAMACAO:
        erros.append(f"Resposta: no máximo {MAX_RECLAMACAO} caracteres.")

    if erros:
        return paginaCandidatura(candidatura, erros, 400)

    guardarResposta(candidatura["numero"], estado, resposta, session["user_id"])

    #Se a reclamação for deferida, a candidatura volta a ser avaliada
    #A resposta à reclamação fica no histórico como justificação
    if estado == "deferida":
        atualizarEstado(candidatura["numero"], candidatura["estado"], "em_avaliacao",
                        candidatura["pontuacao"], session["user_id"], resposta)

    return redirect(url_for("verCandidatura", numero=candidatura["numero"]))

@app.route('/listaReclamacoes', methods=['GET'])
def listaReclamacoes():
    logging.debug("Route /listaReclamacoes called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("juri"):
        return acessoNegado()

    return render_template("ListaReclamacoesT.html", reclamacoes=listarReclamacoes(),
                           estados=ESTADOS_RECLAMACAO)

@app.route('/verDocumento', methods=['GET'])
def verDocumento():
    logging.debug("Route /verDocumento called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    numero = request.args.get("numero", "")

    candidatura = None
    if valida(numero, REGEX_NUMERO):
        candidatura = obterCandidatura(int(numero))

    if not candidatura:
        return mensagem("Documento não encontrado", "Esta candidatura não tem nenhum documento.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    #O candidato só pode ver o seu documento; o júri pode ver todos
    if candidatura["utilizador_id"] != session["user_id"] and not temPerfil("juri"):
        return acessoNegado()

    #Um rascunho ainda não foi submetido: só o próprio candidato o pode ver
    if candidatura["estado"] == "rascunho" and candidatura["utilizador_id"] != session["user_id"]:
        return acessoNegado()

    #Só se abrem ficheiros que pertencem mesmo a esta candidatura
    documentos = listarDocumentos(candidatura)
    nome = request.args.get("nome", "")
    if nome not in documentos:
        return mensagem("Documento não encontrado", "O ficheiro do documento não existe no servidor.",
                        404, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    caminho = os.path.join(PASTA_DOCUMENTOS, candidatura["documento"])
    if os.path.isdir(caminho):
        caminho = os.path.join(caminho, nome)

    return send_file(os.path.abspath(caminho))

#Mostra a candidatura e, para o júri, o formulário com os estados para onde ela pode passar
def paginaCandidatura(candidatura, erros, codigo):
    opcoes = []
    if temPerfil("juri"):
        opcoes = TRANSICOES.get(candidatura["estado"], [])

    #O candidato só pode editar a candidatura enquanto ela ainda não está em avaliação
    pode_editar = candidatura["utilizador_id"] == session["user_id"] and candidatura["estado"] in ESTADOS_EDITAVEIS

    #O candidato pode reclamar se já houver decisão, o prazo estiver aberto e ainda não tiver reclamado
    reclamacao = obterReclamacao(candidatura["numero"])
    #Com uma reclamação por responder, o júri responde primeiro a essa. Ninguém avalia a própria candidatura
    propria = candidatura["utilizador_id"] == session["user_id"]
    if propria or (reclamacao and reclamacao["estado"] in ESTADOS_RECLAMACAO_PENDENTES):
        opcoes = []
    #Uma candidatura com reclamação (mesmo reaberta) já não se pode eliminar
    pode_eliminar = (candidatura["utilizador_id"] == session["user_id"]
                     and candidatura["estado"] in ESTADOS_ELIMINAVEIS
                     and reclamacao is None)

    #O prazo só interessa ao próprio candidato, quando há decisão e ainda não reclamou
    limite = None
    dias = None
    if (candidatura["utilizador_id"] == session["user_id"]
            and candidatura["estado"] in ESTADOS_DECIDIDOS and reclamacao is None):
        limite = obterLimiteReclamacao(candidatura["numero"])
    if limite:
        dias = (limite - date.today()).days

    pode_reclamar = (candidatura["utilizador_id"] == session["user_id"]
                     and candidatura["estado"] in ESTADOS_DECIDIDOS
                     and reclamacao is None
                     and prazoReclamacoesAberto(limite))

    #O júri só pode responder se a reclamação ainda estiver pendente
    pode_responder = (temPerfil("juri") and not propria and reclamacao is not None
                      and reclamacao["estado"] in ESTADOS_RECLAMACAO_PENDENTES)

    #Os documentos enviados com a reclamação têm "reclamacao_" no início do nome
    documentos = listarDocumentos(candidatura)
    anexos = [nome for nome in documentos if nome.startswith("reclamacao_")]

    return render_template("CandidaturaT.html", candidatura=candidatura, estados=ESTADOS,
                           documentos=documentos, anexos=anexos,
                           habilitacoes=listarHabilitacoes(candidatura["utilizador_id"]),
                           limite=limite, dias=dias, dias_alerta=DIAS_ALERTA,
                           opcoes=opcoes, erros=erros, regexes=REGEXES,
                           vagas_cheias=candidatura["aceites"] >= candidatura["vagas"],
                           pode_eliminar=pode_eliminar, pode_editar=pode_editar,
                           justificacao=obterJustificacao(candidatura["numero"]),
                           historico=listarDecisoes(candidatura["numero"]), mostra_autor=temPerfil("juri"),
                           max_justificacao=MAX_JUSTIFICACAO,
                           reclamacao=reclamacao, estados_reclamacao=ESTADOS_RECLAMACAO,
                           pode_reclamar=pode_reclamar, pode_responder=pode_responder,
                           max_reclamacao=MAX_RECLAMACAO,
                           criterios=listarCriterios(candidatura["mestrado_id"]),
                           notas=listarNotas(candidatura["numero"])), codigo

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

    #Um administrador que também se candidatou não pode avaliar a própria candidatura
    if candidatura["utilizador_id"] == session["user_id"]:
        return mensagem("Não é possível", "Não podes avaliar a tua própria candidatura.",
                        403, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    #O estado novo tem de ser um dos que a tabela de transições permite
    if novoEstado not in TRANSICOES.get(candidatura["estado"], []):
        erros.append("Não é possível passar esta candidatura para esse estado.")

    reclamacao = obterReclamacao(candidatura["numero"])
    if reclamacao and reclamacao["estado"] in ESTADOS_RECLAMACAO_PENDENTES:
        erros.append("Há uma reclamação por responder: responde-lhe antes de alterar a decisão.")

    #Para decidir (aceitar ou rejeitar) é preciso uma pontuação entre 0 e 20
    #Se o mestrado tem critérios, a pontuação é a média das notas ponderada pelos pesos
    criterios = listarCriterios(candidatura["mestrado_id"])
    notas = {}
    pontuacaoFinal = candidatura["pontuacao"]
    if novoEstado in ["aceite", "rejeitada"]:
        if criterios:
            total = 0
            for criterio in criterios:
                nota = request.form.get("nota_" + str(criterio["id"]), "").strip()
                if valida(nota, REGEX_PONTUACAO):
                    notas[criterio["id"]] = float(nota.replace(",", "."))
                    total += notas[criterio["id"]] * criterio["peso"]
                else:
                    erros.append(criterio["designacao"] + ": indica uma nota entre 0 e 20.")
            if len(notas) == len(criterios):
                pesoTotal = sum(criterio["peso"] for criterio in criterios)
                pontuacaoFinal = round(total / pesoTotal, 2)
        elif valida(pontuacao, REGEX_PONTUACAO):
            pontuacaoFinal = float(pontuacao.replace(",", "."))
        else:
            erros.append("Pontuação: indica um valor entre 0 e 20.")

    #Não se pode aceitar mais candidatos do que as vagas do mestrado
    if (novoEstado == "aceite" and candidatura["estado"] != "aceite"
            and candidatura["aceites"] >= candidatura["vagas"]):
        erros.append("Todas as vagas deste mestrado já estão preenchidas.")

    #Para aceitar ou rejeitar é preciso justificar a decisão
    if novoEstado in ["aceite", "rejeitada"] and not justificacao:
        erros.append("Justificação: indica o motivo da decisão.")
    if len(justificacao) > MAX_JUSTIFICACAO:
        erros.append(f"Justificação: no máximo {MAX_JUSTIFICACAO} caracteres.")

    if erros:
        return paginaCandidatura(candidatura, erros, 400)

    atualizarEstado(candidatura["numero"], candidatura["estado"], novoEstado, pontuacaoFinal,
                    session["user_id"], justificacao or None, notas)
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
    if candidatura["estado"] not in ESTADOS_ELIMINAVEIS or obterReclamacao(candidatura["numero"]):
        return mensagem("Não é possível eliminar", "Esta candidatura já foi decidida e não pode ser eliminada.",
                        409, "erro", url_for("verCandidatura", numero=candidatura["numero"]), "Voltar à candidatura")

    apagarCandidatura(candidatura["numero"], session["user_id"])

    #Apaga também a fotografia da candidatura, se existir
    if candidatura["foto_perfil"]:
        caminhoFoto = os.path.join(PASTA_FOTOS, candidatura["foto_perfil"])
        if os.path.exists(caminhoFoto):
            os.remove(caminhoFoto)

    #Apaga também os documentos, se existirem
    if candidatura["documento"]:
        caminhoDocumento = os.path.join(PASTA_DOCUMENTOS, candidatura["documento"])
        if os.path.isdir(caminhoDocumento):
            shutil.rmtree(caminhoDocumento)
        elif os.path.exists(caminhoDocumento):
            os.remove(caminhoDocumento)

    return redirect(url_for("minhasCandidaturas"))

#Mostra o formulário de edição; só aparecem os documentos do perfil que ainda não estão na candidatura
def paginaEditar(candidatura, dados, erros, codigo, escolhidos):
    documentos = listarDocumentos(candidatura)
    documentos_perfil = []
    for nome in listarDocumentosPerfil(session["user_id"]):
        if nome not in documentos:
            documentos_perfil.append(nome)

    #Serve para destacar os campos que vieram do perfil
    perfil = obterDadosPessoais(session["user_id"])
    preencherNome(perfil)

    return render_template("FormEditaCandidaturaT.html", candidatura=candidatura, regexes=REGEXES, perfil=perfil,
                           dados=dados, erros=erros, documentos=documentos,
                           documentos_perfil=documentos_perfil, escolhidos=escolhidos,
                           habilitacoes=listarHabilitacoes(session["user_id"])), codigo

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

    dados = {}
    #Num rascunho com campos vazios usa-se o que está no perfil
    pessoais = obterDadosPessoais(session["user_id"])
    preencherNome(pessoais)
    for campo in ["primeiro_nome", "sobrenome", "morada", "nif", "telefone"]:
        dados[campo] = candidatura[campo]
        if not dados[campo]:
            dados[campo] = pessoais[campo]

    return paginaEditar(candidatura, dados, [], 200, [])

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
    for campo in ["primeiro_nome", "sobrenome", "morada", "nif", "telefone"]:
        dados[campo] = request.form.get(campo, "").strip()
    documentos = documentosEnviados()
    atuais = listarDocumentos(candidatura)
    remover = [nome for nome in atuais if nome in request.form.getlist("remover")]
    escolhidos = []
    for nome in documentosEscolhidos():
        if nome not in atuais:
            escolhidos.append(nome)
    total = len(atuais) - len(remover) + len(documentos) + len(escolhidos)

    eraRascunho = candidatura["estado"] == "rascunho"
    continuaRascunho = eraRascunho and request.form.get("acao") == "rascunho"

    erros = validarIdentificacao(dados, continuaRascunho) + validarCandidatura(dados, documentos, continuaRascunho)
    #Fora do rascunho, a candidatura tem de ficar com pelo menos um documento
    if not continuaRascunho and total < 1:
        erros.append("Documentos: a candidatura tem de ter pelo menos um documento.")
    if not continuaRascunho and not listarHabilitacoes(session["user_id"]):
        erros.append("Habilitações: adiciona pelo menos uma na tua área pessoal (clica no teu nome).")
    if (documentos or escolhidos) and total > MAX_DOCUMENTOS:
        erros.append(f"Podes juntar no máximo {MAX_DOCUMENTOS} documentos.")
    #Depois de encerradas as candidaturas, um rascunho já não pode ser submetido
    if eraRascunho and not continuaRascunho and candidatura["candidaturas_encerradas"]:
        erros.append("O período de candidaturas deste mestrado já terminou.")
    if erros:
        return paginaEditar(candidatura, dados, erros, 400, escolhidos)

    pasta = candidatura["documento"]
    if documentos or remover or escolhidos:
        pasta = prepararPasta(candidatura)
        destino = os.path.join(PASTA_DOCUMENTOS, pasta)

        for nome in remover:
            os.remove(os.path.join(destino, nome))
        copiarDocumentosPerfil(pasta, escolhidos)
        guardarDocumentos(pasta, documentos)

    atualizarCandidatura(candidatura["numero"], dados["nif"], dados["telefone"],
                         candidatura["foto_perfil"], pasta)

    atualizarIdentificacao(candidatura["numero"], dados)

    if eraRascunho and not continuaRascunho:
        submeterRascunho(candidatura["numero"])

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

@app.route('/formCriterios', methods=['GET'])
def formCriterios():
    logging.debug("Route /formCriterios called...")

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

    #Mostram-se os critérios que já existem e linhas vazias até ao máximo
    linhas = [{"designacao": c["designacao"], "peso": c["peso"]} for c in listarCriterios(mestrado["id"])]
    while len(linhas) < MAX_CRITERIOS:
        linhas.append({"designacao": "", "peso": ""})

    return render_template("FormCriteriosT.html", mestrado=mestrado, linhas=linhas, erros=[],
                           bloqueado=existemNotas(mestrado["id"]))

@app.route('/guardaCriterios', methods=['POST'])
def guardaCriterios():
    logging.debug("Route /guardaCriterios called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("juri"):
        return acessoNegado()

    id = request.form.get("id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    linhas = []
    for i in range(MAX_CRITERIOS):
        linhas.append({
            "designacao": request.form.get("designacao_" + str(i), "").strip(),
            "peso": request.form.get("peso_" + str(i), "").strip()
        })

    erros = validarCriterios(linhas)
    bloqueado = existemNotas(mestrado["id"])
    if not erros and bloqueado:
        erros.append("Já há candidaturas avaliadas com estes critérios, por isso já não se podem alterar.")

    if erros:
        return render_template("FormCriteriosT.html", mestrado=mestrado, linhas=linhas, erros=erros,
                               bloqueado=bloqueado), 400

    criterios = [linha for linha in linhas if linha["designacao"]]
    guardarCriterios(mestrado["id"], criterios)

    return redirect(url_for("candidaturasMestrado", id=mestrado["id"]))

@app.route('/encerrarCandidaturas', methods=['POST'])
def encerrarCandidaturas():
    logging.debug("Route /encerrarCandidaturas called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    if not temPerfil("juri"):
        return acessoNegado()

    id = request.form.get("id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    encerrarPeriodo(mestrado["id"])

    return redirect(url_for("candidaturasMestrado", id=mestrado["id"]))

@app.route('/listaAceites', methods=['GET'])
def listaAceites():
    logging.debug("Route /listaAceites called...")

    if "user_id" not in session:
        return redirecionarParaLogin()

    id = request.args.get("id", "")

    mestrado = None
    if valida(id, REGEX_NUMERO):
        mestrado = obterMestrado(int(id))

    if not mestrado:
        return mensagem("Mestrado não encontrado", "Não existe nenhum mestrado com esse número.",
                        404, "erro", url_for("listaMestrados"), "Voltar aos mestrados")

    #A lista só é mostrada com as candidaturas encerradas e todas decididas, para não sair incompleta
    publicada = bool(mestrado["candidaturas_encerradas"]) and contarPendentes(mestrado["id"]) == 0
    aceites = listarAceites(mestrado["id"]) if publicada else []

    return render_template("ListaAceitesT.html", mestrado=mestrado, publicada=publicada,
                           aceites=aceites, mostra_pontuacao=temPerfil("juri"))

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