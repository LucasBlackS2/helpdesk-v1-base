import json
from pathlib import Path

import pytest


@pytest.mark.parametrize("rota, servico", [
    ("/auth/eu", "usuarios"), ("/usuarios", "usuarios"), ("/usuarios/3", "usuarios"),
    ("/ativos", "inventario"), ("/chamados/painel", "chamados"), ("/chamados/1/comentarios", "chamados"),
    ("/notificacoes", "notificacoes"),
])
def test_encaminha_para_o_servico_certo(cliente, logado, rota, servico):
    r = cliente.get(rota, headers=logado)
    assert r.status_code == 200 and r.json() == {"servico": servico, "caminho": rota, "query": ""}


def test_repassa_query_corpo_e_token(cliente, logado, servicos):
    r = cliente.patch("/chamados/1/status?x=1", headers=logado, json={"status": "resolvido"})
    assert r.json()["query"] == "x=1"
    enviada = servicos.recebidas[-1]
    assert enviada.method == "PATCH" and json.loads(enviada.content) == {"status": "resolvido"}
    assert enviada.headers["authorization"] == logado["Authorization"]
    assert enviada.headers["x-request-id"]  # id de rastreio criado na entrada


def test_nao_repassa_cabecalhos_internos(cliente, logado, servicos):
    r = cliente.get("/ativos", headers={**logado, "Cookie": "sessao=abc", "X-Forwarded-For": "1.2.3.4"})
    assert "x-interno" not in r.headers and "set-cookie" not in r.headers
    enviada = servicos.recebidas[-1]
    assert "cookie" not in enviada.headers
    assert enviada.headers["x-forwarded-for"] != "1.2.3.4"  # o cliente não consegue forjar o próprio IP


def test_login_e_a_unica_rota_sem_token(cliente, servicos):
    assert cliente.post("/auth/login", json={"email": "a@x.com", "senha": "x"}).status_code == 200
    for metodo, rota in [("get", "/chamados"), ("get", "/usuarios"), ("get", "/ativos"), ("get", "/notificacoes"),
                         ("post", "/chamados"), ("get", "/auth/eu")]:
        assert getattr(cliente, metodo)(rota).status_code == 401, rota
    assert servicos.recebidas[-1].url.path == "/auth/login"  # nada sem token chegou aos serviços


def test_token_invalido_barrado_na_entrada(cliente, servicos):
    assert cliente.get("/chamados", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    assert servicos.recebidas == []


def test_rota_desconhecida(cliente, logado):
    assert cliente.get("/admin", headers=logado).status_code == 404


def test_servico_fora_do_ar_vira_503_claro(cliente, logado, servicos):
    servicos.fora.add("inventario")
    r = cliente.get("/ativos", headers=logado)
    assert r.status_code == 503 and "Inventário" in r.json()["detail"]
    # os outros continuam respondendo
    assert cliente.get("/chamados", headers=logado).status_code == 200


def test_servico_lento_vira_504(cliente, logado, servicos):
    servicos.lento.add("chamados")
    assert cliente.get("/chamados", headers=logado).status_code == 504


def test_saude_mostra_quem_esta_no_ar(cliente, servicos):
    servicos.fora.add("inventario")
    r = cliente.get("/saude").json()
    assert r["status"] == "degradado"
    assert r["servicos"]["inventario"]["status"] == "fora do ar"
    assert r["servicos"]["usuarios"]["status"] == "no ar"


def test_requisicao_grande_demais(cliente, logado):
    corpo = '{"titulo": "' + "x" * 70000 + '"}'
    r = cliente.post("/chamados", headers={**logado, "Content-Type": "application/json"}, content=corpo)
    assert r.status_code == 413


def test_tela_servida_pelo_gateway_com_cabecalhos_de_seguranca(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "HelpDesk TI" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_tela_escapa_o_html():
    js = (Path(__file__).parent.parent / "web" / "app.js").read_text()
    assert "const esc =" in js and "onclick" not in js
