SET NAMES utf8mb4;

-- Reclamação (ou recurso) de um candidato sobre o resultado da sua candidatura.
-- Cada candidatura só pode ter uma reclamação (UNIQUE).
-- O candidato escreve a fundamentação; o júri responde e deferir ou indefere.
-- Quando o estado passa a deferida ou indeferida, a resposta, a data e o júri
-- são obrigatórios. Só se aceitam reclamações até à data fim_reclamacoes do
-- mestrado (verificado no Flask).
CREATE TABLE reclamacoes (
    numero INT AUTO_INCREMENT PRIMARY KEY,
    candidatura_numero INT NOT NULL UNIQUE,
    fundamentacao TEXT NOT NULL,
    estado ENUM('submetida', 'em_analise', 'deferida', 'indeferida') NOT NULL DEFAULT 'submetida',
    data_submissao DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resposta TEXT NULL,
    data_resposta DATETIME NULL,
    juri_id INT NULL,
    FOREIGN KEY (candidatura_numero) REFERENCES candidaturas (numero),
    FOREIGN KEY (juri_id) REFERENCES utilizadores (id),
    CHECK (estado IN ('submetida', 'em_analise')
           OR (resposta IS NOT NULL AND data_resposta IS NOT NULL AND juri_id IS NOT NULL))
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
