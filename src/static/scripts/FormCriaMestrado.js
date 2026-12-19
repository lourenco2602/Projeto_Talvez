// Mostra ou esconde a mensagem de erro que está logo a seguir ao campo.
function mostraErro(campo) {
	const erro = campo.nextElementSibling;
	erro.hidden = campo.validity.valid;
}

const anoLetivo = document.getElementById("ano_letivo");
const vagas = document.getElementById("vagas");

anoLetivo.addEventListener("input", function() { mostraErro(anoLetivo); });
vagas.addEventListener("input", function() { mostraErro(vagas); });
