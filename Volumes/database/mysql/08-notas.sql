SET NAMES utf8mb4;

-- Nota de cada critério em cada candidatura. É com estas notas e com os pesos
-- dos critérios que o Flask calcula a pontuação da candidatura (média ponderada).
-- Se o critério for apagado, as suas notas também são.
CREATE TABLE notas_criterios (
    candidatura_numero INT NOT NULL,
    criterio_id INT NOT NULL,
    nota DECIMAL(4,2) NOT NULL,
    PRIMARY KEY (candidatura_numero, criterio_id),
    FOREIGN KEY (candidatura_numero) REFERENCES candidaturas (numero),
    FOREIGN KEY (criterio_id) REFERENCES criterios (id) ON DELETE CASCADE,
    CHECK (nota BETWEEN 0 AND 20)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
