SET NAMES utf8mb4;

-- Contas de utilizador (registo, confirmação por e-mail e login).
-- A palavra-passe nunca é guardada em texto simples: só o hash (password_hash).
-- Quem se regista fica sempre como candidato; o perfil de júri ou administrador
-- é atribuído diretamente na base de dados.
CREATE TABLE utilizadores (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    email VARCHAR(254) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    perfil ENUM('candidato', 'juri', 'administrador') NOT NULL DEFAULT 'candidato',
    confirmado TINYINT(1) NOT NULL DEFAULT 0,
    criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
