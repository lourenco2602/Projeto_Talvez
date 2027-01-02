# Sistema de Candidaturas para Mestrados

Aplicação web (Flask + MySQL) para gerir candidaturas a mestrados, executada em contentores Docker.

## Requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado e aberto (Windows, macOS ou Linux)
- Git (para obter o projeto)
- Uma conta de e-mail para enviar as mensagens de confirmação de conta

## Como executar

1. Obter o projeto:

   ```
   git clone <link-do-repositorio>
   cd <pasta-do-projeto>
   ```

2. Gerar uma chave secreta:

   ```
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

3. Configurar o e-mail (ver a secção seguinte).

4. Criar na raiz do projeto um ficheiro `.env` com o valor gerado e a palavra-passe de aplicação do e-mail:

   ```
   SECRET_KEY=valor_gerado
   SMTP_PASSWORD=palavra_passe_de_aplicacao
   ```

5. Construir e iniciar os contentores:

   ```
   docker compose -f ComposeListaMestrados.yaml up -d --build
   ```

   No Windows também se pode executar `04-build-Container.bat` e depois `05-start-Compose.bat`.

6. Abrir o navegador em http://localhost

## Configurar o e-mail

O e-mail de confirmação de conta é enviado a partir de uma conta de e-mail à escolha. Para usar a vossa:

1. Em `src/private/settings.json`, alterar `UserName` e `SenderEmail` para o vosso endereço. Se a conta não for do Gmail, alterar também `SMTPHostName` e `SMTPPortNumber`.
2. Gerar uma palavra-passe de aplicação nessa conta (no Gmail: Conta Google > Segurança > Verificação em dois passos > Palavras-passe de aplicações).
3. Colocá-la em `SMTP_PASSWORD`, no ficheiro `.env`.
4. Reiniciar os contentores:

   ```
   docker compose -f ComposeListaMestrados.yaml up -d
   ```

Sem esta configuração, não é possível criar contas novas.

## Autores

Gonçalo Martins nº 14194 e Lourenço Monteiro nº 14198