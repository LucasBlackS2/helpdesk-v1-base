"""Comunicação pela rede: token repassado, timeout, erro claro (503) e disjuntor."""
from app import clientes
from app.clientes import Disjuntor
from tests.test_chamados import abrir


def test_token_do_usuario_e_repassado(cliente, contas, ativo, outros):
    abrir(cliente, contas, ativo)
    assert outros.chamadas[0].headers["authorization"] == contas["ana"]["headers"]["Authorization"]
    assert outros.chamadas[0].url.path == "/ativos/1"


def test_id_de_rastreio_e_repassado(cliente, contas, ativo, outros):
    cliente.post("/chamados", headers={**contas["ana"]["headers"], "X-Request-ID": "rastreio-42"},
                 json={"titulo": "PC parado", "descricao": "Nada acontece", "prioridade": "alta", "ativo_id": 1})
    assert outros.chamadas[0].headers["x-request-id"] == "rastreio-42"


def test_inventario_fora_do_ar_responde_503_claro(cliente, contas, ativo, outros):
    outros.fora.add("inventario")
    r = abrir(cliente, contas, ativo)
    assert r.status_code == 503
    assert "Inventário" in r.json()["detail"] and r.headers["retry-after"]
    # nada foi gravado
    assert cliente.get("/chamados", headers=contas["carla"]["headers"]).json() == []


def test_inventario_lento_responde_503(cliente, contas, ativo, outros):
    outros.lento.add("inventario")
    assert abrir(cliente, contas, ativo).status_code == 503


def test_com_inventario_fora_o_resto_continua(cliente, contas, ativo, outros):
    cid = abrir(cliente, contas, ativo).json()["id"]
    outros.fora.add("inventario")
    h = contas["carla"]["headers"]
    assert cliente.get("/chamados", headers=h).status_code == 200
    assert cliente.get("/chamados/painel", headers=h).status_code == 200
    # chamado sem equipamento não depende do Inventário
    assert cliente.post("/chamados", headers=h, json={"titulo": "Senha", "descricao": "Esqueci", "prioridade": "baixa"}).status_code == 201
    # atribuir depende só de Usuários
    assert cliente.patch(f"/chamados/{cid}/atribuir", headers=h, json={"tecnico_id": 4}).status_code == 200


def test_usuarios_fora_do_ar_impede_so_a_atribuicao(cliente, contas, ativo, outros):
    cid = abrir(cliente, contas, ativo).json()["id"]
    outros.fora.add("usuarios")
    r = cliente.patch(f"/chamados/{cid}/atribuir", headers=contas["carla"]["headers"], json={"tecnico_id": 4})
    assert r.status_code == 503 and "Usuários" in r.json()["detail"]
    assert cliente.get(f"/chamados/{cid}", headers=contas["carla"]["headers"]).json()["status"] == "aberto"


def test_disjuntor_abre_e_para_de_chamar(cliente, contas, ativo, outros):
    outros.fora.add("inventario")
    for _ in range(3):
        abrir(cliente, contas, ativo)
    tentativas = len(outros.chamadas)
    r = abrir(cliente, contas, ativo)
    assert r.status_code == 503
    assert len(outros.chamadas) == tentativas  # não chamou a rede: respondeu na hora
    assert clientes.estado_dos_disjuntores()["inventario"] == "aberto"


def test_disjuntor_volta_ao_normal_depois_do_tempo():
    agora = [0.0]
    d = Disjuntor(falhas_para_abrir=2, segundos_aberto=10, relogio=lambda: agora[0])
    d.registrar_falha()
    d.registrar_falha()
    assert d.estado == "aberto" and not d.permite()
    agora[0] = 11
    assert d.estado == "testando" and d.permite()
    d.registrar_sucesso()
    assert d.estado == "normal"
