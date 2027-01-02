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

// Destaca os campos cujo valor é igual ao que está no perfil.
// Se o candidato alterar o valor, o destaque desaparece.
function marcaPerfil(campo) {
	const igual = campo.value !== "" && campo.value === campo.dataset.perfil;
	campo.parentElement.classList.toggle("do-perfil", igual);
}

document.querySelectorAll("input[data-perfil]").forEach(function(campo) {
	marcaPerfil(campo);
	campo.addEventListener("input", function() { marcaPerfil(campo); });
	// O botão "Limpar" só repõe os valores depois do evento, daí o setTimeout
	campo.form.addEventListener("reset", function() {
		setTimeout(function() { marcaPerfil(campo); });
	});
});
