-- Leituras com IA (importação): o resultado bruto já validado, fora do rascunho. Rascunhos irmãos apontam para a mesma.
-- Fora do histórico de desfazer, como a própria importacao: é registro do que foi lido e gasto, não dado de estudo.
CREATE TABLE leitura_ia (
    id INTEGER PRIMARY KEY,
    fonte_id INTEGER NOT NULL REFERENCES fonte (id) ON DELETE CASCADE,
    modelo TEXT NOT NULL,
    tokens_entrada INTEGER NOT NULL,
    tokens_saida INTEGER NOT NULL,
    custo_brl REAL NOT NULL,
    resultado_json TEXT NOT NULL,
    avisos_json TEXT NOT NULL DEFAULT '[]',
    lida_em TEXT NOT NULL
);
CREATE INDEX idx_leitura_ia_fonte ON leitura_ia (fonte_id);
ALTER TABLE importacao ADD COLUMN leitura_ia_id INTEGER REFERENCES leitura_ia (id) ON DELETE SET NULL;
