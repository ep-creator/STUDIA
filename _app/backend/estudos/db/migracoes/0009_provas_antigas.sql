-- Banco de Provas: provas antigas pertencem à matéria (unidade_id anulável) e ligam questões aos tópicos atuais.
CREATE TABLE lista_nova (
    id INTEGER PRIMARY KEY,
    codigo TEXT NOT NULL,
    titulo TEXT NOT NULL,
    unidade_id INTEGER REFERENCES unidade (id) ON DELETE RESTRICT,
    tipo TEXT NOT NULL DEFAULT 'lista' CHECK (tipo IN ('lista', 'prova')),
    semestre TEXT,
    fonte_id INTEGER REFERENCES fonte (id) ON DELETE SET NULL,
    liberacao TEXT NOT NULL DEFAULT 'auto' CHECK (liberacao IN ('auto', 'aberta', 'travada')),
    ordem INTEGER NOT NULL,
    origem TEXT NOT NULL CHECK (origem IN ('importado', 'manual', 'agente', 'migrado'))
);

INSERT INTO lista_nova (id, codigo, titulo, unidade_id, fonte_id, liberacao, ordem, origem)
SELECT id, codigo, titulo, unidade_id, fonte_id, liberacao, ordem, origem FROM lista;

DROP TABLE lista;
ALTER TABLE lista_nova RENAME TO lista;
CREATE INDEX idx_lista_tipo_semestre ON lista (tipo, semestre DESC);

ALTER TABLE questao ADD COLUMN fora_ementa INTEGER NOT NULL DEFAULT 0 CHECK (fora_ementa IN (0, 1));
ALTER TABLE questao ADD COLUMN topicos_classificados_em TEXT;
-- Quem decidiu os tópicos: 'manual' protege da IA mesmo sem vínculo (ex.: fora da ementa marcada à mão).
ALTER TABLE questao ADD COLUMN classificacao_origem TEXT CHECK (classificacao_origem IN ('agente', 'manual'));

CREATE TABLE questao_topico (
    questao_id INTEGER NOT NULL REFERENCES questao (id) ON DELETE CASCADE,
    topico_id INTEGER NOT NULL REFERENCES topico (id) ON DELETE CASCADE,
    confianca REAL CHECK (confianca BETWEEN 0 AND 1),
    origem TEXT NOT NULL CHECK (origem IN ('agente', 'manual')),
    PRIMARY KEY (questao_id, topico_id)
);
CREATE INDEX idx_questao_topico_topico ON questao_topico (topico_id);
