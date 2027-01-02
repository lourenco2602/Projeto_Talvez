// Os mestrados ficam guardados numa lista; a pesquisa e a ordenação só mudam o que se vê.
let mestrados = [];
let campoOrdenacao = "";
let ordemAscendente = true;

// O perfil do utilizador vem do servidor e decide que botões se mostram em cada linha.
const perfil = document.querySelector("main").dataset.perfil;
const podeCandidatar = (perfil === "candidato" || perfil === "administrador");
const podeAvaliar = (perfil === "juri" || perfil === "administrador");

// Texto de cada estado da candidatura.
const ESTADOS = {
	rascunho: "Rascunho",
	submetida: "Submetida",
	em_avaliacao: "Em avaliação",
	aceite: "Aceite",
	rejeitada: "Rejeitada"
};

// Se a sessão terminou, volta-se ao login e, depois dele, a esta página.
function pedirLogin() {
	const destino = window.location.pathname + window.location.search;
	window.location.href = "/login?next=" + encodeURIComponent(destino);
}

// Pede os mestrados ao servidor (AJAX com XMLHttpRequest) e desenha a tabela.
function carregarMestrados() {
	document.getElementById("estado").textContent = "A carregar...";
	document.getElementById("tabelaMestrados").textContent = "";

	const pedido = new XMLHttpRequest();
	pedido.open("GET", "/listaMestradosRaw");

	pedido.onload = function () {
		if (pedido.status === 200) {
			try {
				mestrados = JSON.parse(pedido.responseText);
				mostrarTabela();
			} catch (erro) {
				// Se a sessão terminou, o servidor responde com a página de login em vez de JSON.
				pedirLogin();
			}
		} else {
			mostrarErro();
		}
	};

	pedido.onerror = mostrarErro;
	pedido.send();
}

// Mostra uma mensagem comum se qualquer um dos pedidos falhar.
function mostrarErro() {
	document.getElementById("estado").textContent = "Não foi possível obter os mestrados. Tenta novamente dentro de instantes.";
}

// Cria uma célula e coloca nela o texto recebido.
function criarCelula(linha, texto, tipo) {
	const celula = document.createElement(tipo);
	celula.textContent = texto;
	linha.appendChild(celula);
	return celula;
}

// Texto sem acentos e em minúsculas, para a pesquisa não depender deles.
function normalizar(texto) {
	return String(texto).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

// Ordena os dados e desenha a tabela novamente.
function ordenarPor(campo) {
	if (campoOrdenacao === campo) {
		ordemAscendente = !ordemAscendente;
	} else {
		campoOrdenacao = campo;
		ordemAscendente = true;
	}

	mostrarTabela();
}

// Cria uma ligação com o aspeto de botão.
function criarLigacao(texto, endereco) {
	const ligacao = document.createElement("a");
	ligacao.className = "botao";
	ligacao.href = endereco;
	ligacao.textContent = texto;
	return ligacao;
}

// Botão riscado e sem ligação, para quando as candidaturas já fecharam.
function criarBotaoFechado(texto) {
	const botao = document.createElement("span");
	botao.className = "botao botao-fechado";
	botao.title = "As candidaturas já fecharam";
	botao.setAttribute("aria-disabled", "true");
	botao.textContent = texto;
	return botao;
}

// Escolhe os botões de cada linha conforme o perfil e o estado da candidatura.
function criarAcoes(mestrado) {
	const celula = document.createElement("td");

	if (podeCandidatar) {
		if (mestrado.candidatura_numero) {
			celula.appendChild(criarLigacao("Ver candidatura", "/verCandidatura?numero=" + encodeURIComponent(mestrado.candidatura_numero)));
		} else if (!mestrado.candidaturas_encerradas) {
			celula.appendChild(criarLigacao("Candidatar", "/detalheMestrado?id=" + encodeURIComponent(mestrado.id)));
		} else {
			celula.appendChild(criarBotaoFechado("Candidatar"));
		}
		celula.appendChild(document.createTextNode(" "));
	}

	if (podeAvaliar) {
		celula.appendChild(criarLigacao("Ver candidaturas", "/candidaturasMestrado?id=" + encodeURIComponent(mestrado.id)));
		celula.appendChild(document.createTextNode(" "));
	}

	celula.appendChild(criarLigacao("Detalhes", "/detalheMestrado?id=" + encodeURIComponent(mestrado.id)));
	return celula;
}

// Cria a tabela com os mestrados que passam o filtro da pesquisa.
function mostrarTabela() {
	const pesquisa = normalizar(document.getElementById("pesquisa").value.trim());
	const visiveis = mestrados.filter(function (mestrado) {
		return normalizar(mestrado.nome).includes(pesquisa);
	});

	if (campoOrdenacao !== "") {
		visiveis.sort(function (mestradoA, mestradoB) {
			let comparacao;
			if (campoOrdenacao === "vagas") {
				comparacao = Number(mestradoA.vagas) - Number(mestradoB.vagas);
			} else {
				comparacao = mestradoA[campoOrdenacao].localeCompare(mestradoB[campoOrdenacao]);
			}
			if (ordemAscendente) return comparacao;
			return -comparacao;
		});
	}

	const estado = document.getElementById("estado");
	if (mestrados.length === 0) {
		estado.textContent = "Ainda não há mestrados registados.";
	} else if (visiveis.length === 0) {
		estado.textContent = "Nenhum mestrado corresponde à pesquisa.";
	} else {
		estado.textContent = visiveis.length + " de " + mestrados.length + " mestrados";
	}

	const tabela = document.createElement("table");
	const cabecalho = document.createElement("thead");
	const linhaCabecalho = document.createElement("tr");

	const colunas = ["nome", "ano_letivo", "vagas"];
	const titulos = ["Nome", "Ano letivo", "Vagas"];
	for (let i = 0; i < colunas.length; i++) {
		const celula = criarCelula(linhaCabecalho, "", "th");
		const botao = document.createElement("button");
		botao.type = "button";
		botao.textContent = titulos[i];
		if (campoOrdenacao === colunas[i]) {
			botao.textContent += ordemAscendente ? " \u25B2" : " \u25BC";
			celula.setAttribute("aria-sort", ordemAscendente ? "ascending" : "descending");
		}
		botao.onclick = function () { ordenarPor(colunas[i]); };
		celula.appendChild(botao);
	}
	if (podeCandidatar) {
		criarCelula(linhaCabecalho, "A minha candidatura", "th");
	}
	criarCelula(linhaCabecalho, "", "th");
	cabecalho.appendChild(linhaCabecalho);
	tabela.appendChild(cabecalho);

	const corpo = document.createElement("tbody");
	for (let i = 0; i < visiveis.length; i++) {
		const mestrado = visiveis[i];
		const linha = document.createElement("tr");

		// O aspeto da linha muda conforme as candidaturas estejam abertas ou fechadas.
		linha.className = mestrado.candidaturas_encerradas ? "mestrado-fechado" : "mestrado-aberto";

		const celulaNome = criarCelula(linha, mestrado.nome + " ", "td");
		const etiqueta = document.createElement("span");
		etiqueta.className = "etiqueta";
		etiqueta.textContent = mestrado.candidaturas_encerradas ? "Fechadas" : "Abertas";
		celulaNome.appendChild(etiqueta);
		criarCelula(linha, mestrado.ano_letivo, "td");
		criarCelula(linha, mestrado.vagas, "td");
		if (podeCandidatar) {
			let texto = "-";
			if (mestrado.candidatura_estado) {
				texto = ESTADOS[mestrado.candidatura_estado];
			}
			const celulaEstado = criarCelula(linha, "", "td");
			const textoEstado = document.createElement("span");
			textoEstado.className = "estado-" + mestrado.candidatura_estado;
			textoEstado.textContent = texto;
			celulaEstado.appendChild(textoEstado);
		}
		linha.appendChild(criarAcoes(mestrado));
		corpo.appendChild(linha);
	}

	tabela.appendChild(corpo);
	document.getElementById("tabelaMestrados").replaceChildren(tabela);
}

// Liga os controlos da página e carrega a lista.
function iniciarPagina() {
	document.getElementById("pesquisa").addEventListener("input", mostrarTabela);
	carregarMestrados();
}

iniciarPagina();
