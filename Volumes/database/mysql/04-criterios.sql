SET NAMES utf8mb4;

-- Critérios de seriação de cada mestrado, definidos pelo júri.
-- Cada critério tem uma designação e um peso entre 0 e 100.
-- A soma dos pesos de um mestrado tem de dar 100: como envolve várias linhas,
-- essa regra é verificada no Flask, ao guardar os critérios.
CREATE TABLE criterios (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mestrado_id INT NOT NULL,
    designacao VARCHAR(100) NOT NULL,
    peso INT NOT NULL,
    UNIQUE (mestrado_id, designacao),
    FOREIGN KEY (mestrado_id) REFERENCES mestrados (id) ON DELETE CASCADE,
    CHECK (peso BETWEEN 0 AND 100)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

INSERT INTO criterios (mestrado_id, designacao, peso) VALUES
    (1, 'Média de licenciatura', 40),
    (1, 'Experiência profissional', 30),
    (1, 'Entrevista', 20),
    (1, 'Certificações', 10),
    (2, 'Média de licenciatura', 50),
    (2, 'Experiência profissional', 30),
    (2, 'Entrevista', 20),
    (3, 'Média de licenciatura', 50),
    (3, 'Projeto ou portefólio', 30),
    (3, 'Entrevista', 20);
