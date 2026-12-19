const palavraPasse = document.getElementById("password");
const confirmacao = document.getElementById("confirmar_password");
const nome = document.getElementById("nome");
const email = document.getElementById("email");

nome.addEventListener("input", function(){
	const erro = nome.nextElementSibling;
	erro.hidden = nome.validity.valid;
});

email.addEventListener("input", function(){
	const erro = email.nextElementSibling;
	erro.hidden = email.validity.valid;
});

palavraPasse.addEventListener("input", function() {
	const erro = palavraPasse.nextElementSibling.nextElementSibling;
	erro.hidden = palavraPasse.validity.valid;
});

function verificarConfirmacao() {
	const erro = confirmacao.nextElementSibling;
	if (confirmacao.value !== "" && confirmacao.value !== palavraPasse.value) {
		confirmacao.setCustomValidity("As palavras-passe não coincidem.");
		erro.hidden = false;
	} else {
		confirmacao.setCustomValidity("");
		erro.hidden = true;
	}
}

palavraPasse.addEventListener("input", verificarConfirmacao);
confirmacao.addEventListener("input", verificarConfirmacao);
