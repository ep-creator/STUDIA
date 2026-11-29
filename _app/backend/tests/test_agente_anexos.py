import base64
import datetime
from contextlib import contextmanager

import pymupdf
from fastapi.testclient import TestClient

from estudos.agente import conversas
from estudos.agente.anexos import salvar_anexo
from estudos.agente.ferramentas import Ambiente
from estudos.agente.laco import responder
from estudos.agente.modelo import Anexo, ModeloFalso, Texto, Turno, Uso, _conteudo
from estudos.agente.papeis import carregar_papel
from estudos.config import Settings
from estudos.db.conexao import conectar
from estudos.historico import operacao
from estudos.main import create_app
from estudos.modelos import QuestaoEntrada
from estudos.repos import fontes, listas, unidades
from estudos.workspace import criar_materia

PNG_MINIMO = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _setup_materia(tmp_path):
    app_dir = tmp_path / "_app"
    ws = tmp_path / "ws"
    app_dir.mkdir(exist_ok=True)
    ws.mkdir(exist_ok=True)
    ref = criar_materia(ws, "Cálculo 2")
    con = conectar(ref.db)
    with operacao(con, "base", ref.pasta) as op:
        uid_u = unidades.criar(op, 1, "U1")
        lid = listas.criar(op, "L1", "Lista 1", uid_u)
        ids = listas.sincronizar_questoes(op, lid, [QuestaoEntrada("1", enunciado_md="Calcule $x^2$.")])
        qid = ids["1"]
    con.close()
    return Settings(workspace=ws, app_dir=app_dir), ref, qid


def test_conteudo_turno_usuario_serializa_inlinedata():
    turno = Turno("usuario", "Veja meu passo", anexos=[Anexo("image/png", "QUJD")])
    assert _conteudo(turno) == {
        "role": "user",
        "parts": [
            {"text": "Veja meu passo"},
            {"inlineData": {"mimeType": "image/png", "data": "QUJD"}},
        ],
    }


def test_upload_anexo_valida_tipo_e_laco_hidrata_ultimas_imagens(tmp_path):
    settings, ref, qid = _setup_materia(tmp_path)
    app = create_app(settings)
    modelo = ModeloFalso([[Texto("Passo certo."), Uso(10, 5)], [Texto("Ótimo."), Uso(12, 6)]])
    app.state.fabrica_modelo = lambda _s: modelo
    c = TestClient(app, base_url="http://127.0.0.1:8790")

    invalido = c.post(f"/api/materias/{ref.uid}/agente/anexos", files={"arquivo": ("x.txt", b"nao eh imagem", "text/plain")})
    assert invalido.status_code == 422

    ok = c.post(f"/api/materias/{ref.uid}/agente/anexos", files={"arquivo": ("foto.png", PNG_MINIMO, "image/png")})
    assert ok.status_code == 200
    caminho = ok.json()["caminho"]
    assert caminho.startswith("anexos_ia/")

    # Envia mensagem apenas com imagem (sem texto)
    r = c.post(f"/api/materias/{ref.uid}/agente/mensagem", json={
        "alvo": f"questao:{qid}", "papel": "tutor", "anexos": [caminho],
    })
    assert r.status_code == 200
    assert "Passo certo." in r.text
    assert len(modelo.pedidos[0][1][-1].anexos) == 1
    assert modelo.pedidos[0][1][-1].anexos[0].mime == "image/png"

    # Conversa persistiu o caminho do anexo
    conv = c.get(f"/api/materias/{ref.uid}/agente/conversa?alvo=questao:{qid}&papel=tutor").json()
    assert conv["mensagens"][0]["anexos"] == [caminho]

    # Próxima mensagem ainda inclui a imagem recente no histórico enviado ao modelo
    r2 = c.post(f"/api/materias/{ref.uid}/agente/mensagem", json={
        "alvo": f"questao:{qid}", "papel": "tutor", "texto": "E agora?",
    })
    assert r2.status_code == 200
    assert len(modelo.pedidos[1][1][0].anexos) == 1


def test_laco_limita_imagens_antigas_no_historico(tmp_path):
    settings, ref, qid = _setup_materia(tmp_path)
    con = conectar(ref.db)
    a1 = salvar_anexo(ref.pasta, PNG_MINIMO)["caminho"]
    a2 = salvar_anexo(ref.pasta, PNG_MINIMO)["caminho"]
    a3 = salvar_anexo(ref.pasta, PNG_MINIMO)["caminho"]
    conv = conversas.conversa_ativa(con, f"questao:{qid}", "tutor")
    for caminho in (a1, a2, a3):
        conversas.adicionar(con, conv.id, "voce", "olha", anexos=[caminho])
        conversas.adicionar(con, conv.id, "agente", "vi")

    modelo = ModeloFalso([[Texto("Certo."), Uso(5, 5)]])

    @contextmanager
    def acao(desc: str):
        with operacao(con, desc, ref.pasta) as op:
            yield op

    amb = Ambiente(con, ref.pasta, settings, f"questao:{qid}", acao)
    list(responder(amb, modelo, carregar_papel("tutor"), "Mais uma", False, settings.workspace, datetime.date(2026, 11, 27)))
    turnos_enviados = [t for t in modelo.pedidos[0][1] if t.autor == "usuario"]
    # Primeiras 1 imagem antiga não vai como inlineData, últimas 2 vão
    assert len(turnos_enviados[0].anexos) == 0
    assert len(turnos_enviados[1].anexos) == 1
    assert len(turnos_enviados[2].anexos) == 1
    con.close()


def test_renderizar_pagina_pdf_em_png(tmp_path):
    settings, ref, _ = _setup_materia(tmp_path)
    pdf_path = ref.pasta / "fontes" / "livros" / "teste.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Pagina 1 teste")
    doc.save(pdf_path)
    doc.close()

    con = conectar(ref.db)
    with operacao(con, "fonte", ref.pasta) as op:
        fid = fontes.registrar(op, "livro", "fontes/livros/teste.pdf", "Teste", 1)
    con.close()

    c = TestClient(create_app(settings), base_url="http://127.0.0.1:8790")
    ok = c.get(f"/api/materias/{ref.uid}/fontes/{fid}/pagina/1")
    assert ok.status_code == 200
    assert ok.headers["content-type"] == "image/png"
    assert ok.content.startswith(b"\x89PNG")
    assert c.get(f"/api/materias/{ref.uid}/fontes/{fid}/pagina/2").status_code == 404
