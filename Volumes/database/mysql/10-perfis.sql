SET NAMES utf8mb4;

-- Dados pessoais que o candidato guarda na sua área e que preenchem as candidaturas.
CREATE TABLE IF NOT EXISTS perfis (
    utilizador_id INT PRIMARY KEY,
    primeiro_nome VARCHAR(100) NOT NULL DEFAULT '',
    sobrenome VARCHAR(100) NOT NULL DEFAULT '',
    morada VARCHAR(200) NOT NULL DEFAULT '',
    nif VARCHAR(9) NOT NULL DEFAULT '',
    telefone VARCHAR(30) NOT NULL DEFAULT '',
    FOREIGN KEY (utilizador_id) REFERENCES utilizadores (id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
