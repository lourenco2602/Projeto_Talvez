// Mostra ou esconde a mensagem de erro que está logo a seguir ao campo.
function mostraErro(campo) {
	const erro = campo.nextElementSibling;
	erro.hidden = campo.validity.valid;
}

const anoLetivo = document.getElementById("ano_letivo");
const vagas = document.getElementById("vagas");

anoLetivo.addEventListener("input", function() {
	// O segundo ano tem de ser o ano a seguir ao primeiro e não pode ser um ano letivo já passado.
	const anos = anoLetivo.value.split("/");
	// O ano letivo começa em setembro (os meses contam a partir de 0).
	const hoje = new Date();
	const anoAtual = hoje.getMonth() >= 8 ? hoje.getFullYear() : hoje.getFullYear() - 1;
	if (Number(anos[1]) === Number(anos[0]) + 1 && Number(anos[0]) >= anoAtual) {
		anoLetivo.setCustomValidity("");
	} else {
		anoLetivo.setCustomValidity("Ano letivo inválido");
	}
	mostraErro(anoLetivo);
});
vagas.addEventListener("input", function() { mostraErro(vagas); });
