SET NAMES utf8mb4;

-- Histórico de decisões, para auditoria: quem decidiu, sobre que candidatura,
-- o que mudou e quando. Os ajustes à seriação e as alterações de decisão
-- têm de ter justificação.
CREATE TABLE decisoes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    candidatura_numero INT NOT NULL,
    autor_id INT NOT NULL,
    tipo ENUM('avaliacao', 'admissao', 'alteracao_decisao', 'ajuste_seriacao', 'resposta_reclamacao') NOT NULL,
    estado_anterior ENUM('submetida', 'em_avaliacao', 'aceite', 'lista_espera', 'rejeitada') NULL,
    estado_novo ENUM('submetida', 'em_avaliacao', 'aceite', 'lista_espera', 'rejeitada') NULL,
    justificacao TEXT NULL,
    data_decisao DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (candidatura_numero) REFERENCES candidaturas (numero),
    FOREIGN KEY (autor_id) REFERENCES utilizadores (id),
    CHECK (tipo NOT IN ('alteracao_decisao', 'ajuste_seriacao') OR justificacao IS NOT NULL)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
