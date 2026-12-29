SET NAMES utf8mb4;

-- Mestrados a que os candidatos se podem candidatar (criados pelo administrador).
-- Cada linha é uma edição: tem um ano letivo e um número limitado de vagas.
-- fim_reclamacoes é o último dia em que os candidatos podem apresentar reclamação.
-- Enquanto estiver vazio (NULL), ainda não se aceitam reclamações.
CREATE TABLE mestrados (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    descricao TEXT NOT NULL,
    ano_letivo CHAR(9) NOT NULL,
    vagas INT NOT NULL,
    fim_reclamacoes DATE NULL,
    candidaturas_encerradas BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (nome, ano_letivo),
    CHECK (vagas > 0)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

INSERT INTO mestrados (nome, descricao, ano_letivo, vagas, fim_reclamacoes) VALUES
    ('Mestrado em Cibersegurança',
     'Formação avançada em segurança de redes, sistemas e aplicações, com componente prática de deteção e resposta a incidentes.',
     '2026/2027', 4, '2027-01-15'),
    ('Mestrado em Engenharia de Software',
     'Métodos e ferramentas para especificar, desenhar, testar e manter sistemas de software de grande dimensão.',
     '2026/2027', 6, '2027-01-15'),
    ('Mestrado em Ciência de Dados',
     'Análise e modelação de grandes volumes de dados, aprendizagem automática e visualização de resultados.',
     '2026/2027', 5, NULL);
