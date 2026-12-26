SET NAMES utf8mb4;

-- Lista de seriação de um mestrado: provisória (para os candidatos reclamarem)
-- ou definitiva (publicada depois de terminado o prazo de reclamações).
-- Cada mestrado tem no máximo uma lista de cada tipo.
CREATE TABLE listas_seriacao (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mestrado_id INT NOT NULL,
    tipo ENUM('provisoria', 'definitiva') NOT NULL,
    data_publicacao DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (mestrado_id, tipo),
    FOREIGN KEY (mestrado_id) REFERENCES mestrados (id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Lugar de cada candidatura numa lista, com a pontuação final (0 a 20).
-- Se o júri reordenar a lista à mão, a justificação fica em justificacao_ajuste.
-- Não há dois lugares iguais na mesma lista, nem a mesma candidatura duas vezes.
CREATE TABLE posicoes_seriacao (
    lista_id INT NOT NULL,
    candidatura_numero INT NOT NULL,
    lugar INT NOT NULL,
    pontuacao_final DECIMAL(4,2) NOT NULL,
    justificacao_ajuste TEXT NULL,
    PRIMARY KEY (lista_id, candidatura_numero),
    UNIQUE (lista_id, lugar),
    FOREIGN KEY (lista_id) REFERENCES listas_seriacao (id) ON DELETE CASCADE,
    FOREIGN KEY (candidatura_numero) REFERENCES candidaturas (numero),
    CHECK (lugar >= 1),
    CHECK (pontuacao_final BETWEEN 0 AND 20)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
