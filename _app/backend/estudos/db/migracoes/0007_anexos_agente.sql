-- Anexos de imagem (fotos e prints de resoluções) enviados ao assistente.
ALTER TABLE mensagem ADD COLUMN anexos_json TEXT NOT NULL DEFAULT '[]';
