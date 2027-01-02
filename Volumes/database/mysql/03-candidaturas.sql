SET NAMES utf8mb4;

-- Candidaturas dos candidatos aos mestrados.
-- O número da candidatura começa em 1001, por isso tem sempre 4 dígitos.
-- O UNIQUE (utilizador_id, mestrado_id) impede candidatar-se duas vezes ao mesmo
-- mestrado: se for rejeitado, o candidato usa o recurso em vez de uma nova candidatura.
-- O estado é alterado pelo júri (as transições permitidas são verificadas no Flask).
-- A pontuação (0 a 20) é atribuída pelo júri e serve para ordenar a lista de seriação.
CREATE TABLE candidaturas (
    numero INT AUTO_INCREMENT PRIMARY KEY,
    utilizador_id INT NOT NULL,
    mestrado_id INT NOT NULL,
    primeiro_nome VARCHAR(100) NOT NULL DEFAULT '',
    sobrenome VARCHAR(100) NOT NULL DEFAULT '',
    morada VARCHAR(200) NOT NULL DEFAULT '',
    nif CHAR(9) NOT NULL,
    telefone VARCHAR(30) NOT NULL,
    foto_perfil VARCHAR(255) NULL,
    documento VARCHAR(255) NULL,
    estado ENUM('submetida', 'em_avaliacao', 'aceite', 'rejeitada', 'rascunho')
        NOT NULL DEFAULT 'submetida',
    pontuacao DECIMAL(4,2) NULL,
    data_submissao TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (utilizador_id, mestrado_id),
    FOREIGN KEY (utilizador_id) REFERENCES utilizadores (id),
    FOREIGN KEY (mestrado_id) REFERENCES mestrados (id),
    CHECK (pontuacao IS NULL OR pontuacao BETWEEN 0 AND 20)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci AUTO_INCREMENT = 1001;
