SET NAMES utf8mb4;

-- DADOS DE TESTE (apagar este ficheiro antes de entregar o projeto).
-- Todas as contas têm a palavra-passe  Teste1234  e já estão confirmadas,
-- por isso não é preciso receber e-mails para experimentar a aplicação.

INSERT INTO utilizadores (nome, email, password_hash, perfil, confirmado) VALUES
    ('Administrador', 'admin@enidh.pt', 'scrypt:32768:8:1$MzBoQALx04YIy7gl$3fbef58a49d0ad30617d61b860210c060bcb7d9981b2ae8f9190c1ba948881e575a6596cabc4aad0ac1de04eb09dd4225389b5fc5f9de553013b3e545e736f05', 'administrador', 1),
    ('Ana Ferreira', 'ana.ferreira@enidh.pt', 'scrypt:32768:8:1$i8byWGPKxf0BHGf8$9b5785b1bb981c7537f72afff3c34c9cc15889df661ebf5e98d78237718e527ca5a1f014881a65f54b46d2381239e5f32712f0ec4e3a77f6db40e39228e6c8ea', 'juri', 1),
    ('Rui Almeida', 'rui.almeida@enidh.pt', 'scrypt:32768:8:1$i3IhlIgZIQLV10X0$768c27a84c2f7ea10964eff3841fbcf8fe21c7fc287eb3d5704b0552f2044879ce935d576e8075b3b607f3c2739bcb3d6323c2c0283bd0c8a2d720c76eb1b772', 'juri', 1),
    ('Sofia Pereira', 'sofia.pereira@outlook.com', 'scrypt:32768:8:1$oaqKufVDKQ7TgR1F$d725399522845d7b4b34f0570dd585410cb7feb82b7b47ee861a94d64764b5d809c845508e09c2087acabf758ea99dc8f3c6044d8ac1b893f418c4333ede3251', 'candidato', 1),
    ('João Silva', 'joao.silva@outlook.com', 'scrypt:32768:8:1$l4AAnmkm4xO3IJux$9cd086ec5b3b22d824ad3d4b1fb01a3bfafde2a10f14d6d64a9ad8f114a12b41ab2ddb649fe914d29f994added142bc4e53f9726e8a8b4f889de570004a3828f', 'candidato', 1),
    ('Maria Santos', 'maria.santos@outlook.com', 'scrypt:32768:8:1$wmqZhThvAnBQ1vI7$0dcaba869b1fb8bdc140e3a54ac8014725f195406b54ea653bc058cbb1b410c2e40124632fd7ddb01708f8737cdf3bbe7f89f38de6bc79ac86f249b5825ab16e', 'candidato', 1);

-- Algumas candidaturas em estados diferentes, ao Mestrado em Cibersegurança (id 1).
-- As fotografias já existem na pasta src/static/images/profile.
INSERT INTO candidaturas (utilizador_id, mestrado_id, nif, telefone, foto_perfil, estado, pontuacao) VALUES
    (4, 1, '353512818', '+351 928869753', '5791.jpeg', 'aceite', 18.00),
    (5, 1, '226021904', '+351 911574173', '2622.jpeg', 'em_avaliacao', NULL),
    (6, 1, '216983681', '+351 998510676', '3816.jpeg', 'submetida', NULL),
    (4, 2, '353512818', '+351 928869753', '5791.jpeg', 'submetida', NULL);
