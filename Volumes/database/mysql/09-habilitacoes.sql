SET NAMES utf8mb4;

-- Habilitações académicas de cada candidato, preenchidas na sua área pessoal.
-- Para submeter uma candidatura é preciso ter pelo menos uma (verificado no Flask).
CREATE TABLE IF NOT EXISTS habilitacoes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    utilizador_id INT NOT NULL,
    grau VARCHAR(30) NOT NULL,
    curso VARCHAR(150) NOT NULL,
    instituicao VARCHAR(150) NOT NULL,
    ano_conclusao INT NOT NULL,
    media DECIMAL(4,2) NOT NULL,
    FOREIGN KEY (utilizador_id) REFERENCES utilizadores (id) ON DELETE CASCADE,
    CHECK (media BETWEEN 0 AND 20)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
