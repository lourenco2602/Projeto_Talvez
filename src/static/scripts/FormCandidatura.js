// Mostra ou esconde a mensagem de erro que está logo a seguir ao campo.
function mostraErro(campo) {
	const erro = campo.nextElementSibling;
	erro.hidden = campo.validity.valid;
}

// Confirma o NIF e o telemóvel com as mesmas expressões regulares do servidor.
function validaDados(formulario) {
	const nif = new RegExp(formulario.dataset.regexNif);
	const telefone = new RegExp(formulario.dataset.regexTelefone);

	if (!nif.test(formulario.nif.value)) {
		alert("O NIF deve ter exatamente 9 dígitos.");
		return false;
	}
	if (!telefone.test(formulario.telefone.value)) {
		alert("O telemóvel deve ter o formato +351 912345678.");
		return false;
	}
	return true;
}

const nif = document.getElementById("nif");
const telefone = document.getElementById("telefone");

nif.addEventListener("input", function() { mostraErro(nif); });
telefone.addEventListener("input", function() { mostraErro(telefone); });
