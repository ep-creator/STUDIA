"""Envio de fotos e textos para importar: formato pelo nome e pelo conteúdo, rascunho vazio, sem abrir como PDF."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from estudos.config import carregar_settings
from estudos.db.conexao import conectar
from estudos.erros import DadoInvalido
from estudos.importacao import formatos
from estudos.importacao.pipeline import rascunho_vazio
from estudos.main import create_app
from estudos.repos import importacoes
from pdfs_sinteticos import criar_pdf

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 40
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 30


@pytest.mark.parametrize("inicio,nome,formato", [
    (b"%PDF-1.7", "a.pdf", "pdf"), (b"%PDF-1.7", "sem-extensao", "pdf"), (JPG, "a.jpg", "imagem"),
    (JPG, "a.JPEG", "imagem"), (PNG, "a.png", "imagem"), (WEBP, "a.webp", "imagem"), (b"Aula 1", "a.txt", "texto"),
])
def test_detectar(inicio, nome, formato):
    assert formatos.detectar(inicio[:16], nome) == formato


@pytest.mark.parametrize("inicio,nome", [(b"%PDF-1.7", "a.png"), (PNG, "a.jpg"), (b"MZ\x90\x00", "a.exe"), (b"%PDF", "a.docx")])
def test_detectar_recusa(inicio, nome):
    with pytest.raises(DadoInvalido):
        formatos.detectar(inicio, nome)


def test_heic_pede_jpg_ou_png():
    with pytest.raises(DadoInvalido) as e:
        formatos.detectar(b"\x00\x00\x00\x18ftypheic", "foto.HEIC")
    assert "JPG ou PNG" in str(e.value)


def test_mime(tmp_path):
    assert [formatos.mime(tmp_path / n) for n in ("a.pdf", "a.jpg", "a.jpeg", "a.png", "a.webp", "a.txt")] == [
        "application/pdf", "image/jpeg", "image/jpeg", "image/png", "image/webp", "text/plain"]


def test_ler_texto(tmp_path):
    (tmp_path / "bom.txt").write_bytes("﻿Aula 1: Vetores".encode("utf-8"))
    (tmp_path / "win.txt").write_bytes("Geometria Analítica\r\n\tprova".encode("cp1252"))
    (tmp_path / "bin.txt").write_bytes(b"a\x00b")
    assert formatos.ler_texto(tmp_path / "bom.txt") == "Aula 1: Vetores"
    assert formatos.ler_texto(tmp_path / "win.txt") == "Geometria Analítica\r\n\tprova"
    with pytest.raises(DadoInvalido):
        formatos.ler_texto(tmp_path / "bin.txt")


@pytest.fixture
def api(tmp_path):
    (tmp_path / "_app").mkdir()
    cliente = TestClient(create_app(carregar_settings(tmp_path / "_app", tmp_path, ambiente={})), base_url="http://127.0.0.1:8790")
    uid = cliente.post("/api/materias", json={"nome": "Cálculo 2"}).json()["uid"]
    pasta = next(p for p in tmp_path.iterdir() if (p / "materia.db").is_file())
    return cliente, f"/api/materias/{uid}/importacoes", pasta


def _enviar(cliente, base, nome, dados, mime="application/octet-stream"):
    return cliente.post(base, files={"arquivo": (nome, dados, mime)})


def test_enviar_imagem(api):
    cliente, base, pasta = api
    r = _enviar(cliente, base, "print do sigaa.png", PNG, "image/png")
    assert r.status_code == 201
    imp = r.json()
    assert imp["tipo"] == "outro" and imp["pendencias"] >= 1
    with closing(conectar(pasta / "materia.db")) as con:
        fonte = con.execute("SELECT caminho, paginas FROM fonte WHERE id = ?", (imp["fonte_id"],)).fetchone()
    assert fonte["caminho"].startswith("fontes/documentos/") and fonte["caminho"].endswith(".png") and fonte["paginas"] == 1
    assert (pasta / fonte["caminho"]).read_bytes() == PNG


def test_enviar_texto_cp1252(api):
    cliente, base, _ = api
    assert _enviar(cliente, base, "colado.txt", "Prova 1: 23/09 — Geometria Analítica".encode("cp1252")).status_code == 201


def test_enviar_texto_binario_recusado(api):
    cliente, base, pasta = api
    assert _enviar(cliente, base, "x.txt", b"a\x00b\x01c").status_code == 422
    with closing(conectar(pasta / "materia.db")) as con:
        assert con.execute("SELECT count(*) FROM fonte").fetchone()[0] == 0


def test_enviar_pdf_continua_igual(api, tmp_path):
    cliente, base, _ = api
    pdf = criar_pdf(tmp_path / "programa.pdf", ["Programa\n1ª unidade\n• Vetores\n• Retas"])
    r = _enviar(cliente, base, "programa.pdf", pdf.read_bytes(), "application/pdf")
    assert r.status_code == 201
    assert r.json()["proposta"].get("observacao") != 'Use "Ler com IA" para extrair o planejamento.'


def test_reenvio_com_rascunho_pendente_qualquer(api):
    cliente, base, pasta = api
    primeira = _enviar(cliente, base, "a.png", PNG).json()
    with closing(conectar(pasta / "materia.db")) as con:
        irma = importacoes.criar(con, primeira["fonte_id"], "programa", rascunho_vazio("programa"))
        importacoes.marcar(con, irma, "confirmada")
        con.commit()
    r = _enviar(cliente, base, "a.png", PNG)
    assert r.status_code == 200 and r.json()["id"] == primeira["id"]


def test_reprocessar_imagem_sem_abrir_pdf(api):
    cliente, base, _ = api
    imp = _enviar(cliente, base, "a.png", PNG).json()
    r = cliente.post(f"{base}/{imp['id']}/tipo", json={"tipo": "calendario"})
    assert r.status_code == 200
    proposta = r.json()["proposta"]
    assert {k: proposta[k] for k in rascunho_vazio("calendario")} == rascunho_vazio("calendario")
    referencia = cliente.post(f"{base}/{imp['id']}/tipo", json={"tipo": "outro"}).json()
    assert referencia["pendencias"] == 0
    assert cliente.post(f"{base}/{imp['id']}/confirmar").status_code == 200


def test_reprocessar_imagem_como_livro_recusado(api):
    cliente, base, _ = api
    imp = _enviar(cliente, base, "a.png", PNG).json()
    r = cliente.post(f"{base}/{imp['id']}/tipo", json={"tipo": "livro"})
    assert r.status_code == 422 and "Livros e listas precisam ser PDF." in r.json()["erro"]
