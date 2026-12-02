-- Simulados feitos (provas antigas como a de verdade): para ver a evolução de um simulado para o outro.
CREATE TABLE simulado (
    id INTEGER PRIMARY KEY,
    titulo TEXT NOT NULL,
    feito_em TEXT NOT NULL,
    duracao_s INTEGER NOT NULL CHECK (duracao_s >= 0),
    questoes INTEGER NOT NULL CHECK (questoes > 0),
    acertos INTEGER NOT NULL DEFAULT 0 CHECK (acertos >= 0),
    erros INTEGER NOT NULL DEFAULT 0 CHECK (erros >= 0),
    duvidas INTEGER NOT NULL DEFAULT 0 CHECK (duvidas >= 0),
    nota REAL CHECK (nota IS NULL OR nota BETWEEN 0 AND 10),
    questao_ids TEXT NOT NULL   -- JSON: as questões, na ordem em que foram feitas
);
CREATE INDEX idx_simulado_feito_em ON simulado (feito_em DESC);
