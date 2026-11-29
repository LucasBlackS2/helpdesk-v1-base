from datetime import datetime, timedelta, timezone

import jwt

from helpdesk_comum.config import JWT_EMISSOR

PC = {"patrimonio": "PAT-1", "tipo": "computador", "descricao": "Dell", "setor": "TI"}


def test_tecnico_cadastra_ativo_e_filtra_por_setor(cliente, contas):
    h = contas["carla"]
    cliente.post("/ativos", headers=h, json={"patrimonio": "PAT-1", "tipo": "impressora", "descricao": "HP", "setor": "RH"})
    cliente.post("/ativos", headers=h, json={"patrimonio": "PAT-2", "tipo": "computador", "descricao": "Dell", "setor": "TI"})
    assert len(cliente.get("/ativos", params={"setor": "RH"}, headers=h).json()) == 1


def test_obter_ativo(cliente, contas):
    aid = cliente.post("/ativos", headers=contas["carla"], json=PC).json()["id"]
    assert cliente.get(f"/ativos/{aid}", headers=contas["ana"]).json()["patrimonio"] == "PAT-1"


def test_ativo_inexistente(cliente, contas):
    assert cliente.get("/ativos/999", headers=contas["ana"]).status_code == 404


def test_patrimonio_repetido(cliente, contas):
    cliente.post("/ativos", headers=contas["carla"], json=PC)
    assert cliente.post("/ativos", headers=contas["carla"], json=PC).status_code == 422


def test_patrimonio_com_caracteres_invalidos(cliente, contas):
    assert cliente.post("/ativos", headers=contas["carla"], json={**PC, "patrimonio": "PAT 1; DROP"}).status_code == 422


# ---------- segurança ----------

def test_rotas_exigem_login(cliente):
    for metodo, rota in [("get", "/ativos"), ("get", "/ativos/1"), ("post", "/ativos")]:
        assert getattr(cliente, metodo)(rota).status_code == 401, rota


def test_solicitante_nao_cadastra_ativo(cliente, contas):
    r = cliente.post("/ativos", headers=contas["ana"], json={**PC, "patrimonio": "PAT-9"})
    assert r.status_code == 403


def test_token_assinado_com_outro_segredo(cliente):
    agora = datetime.now(timezone.utc)
    falso = jwt.encode({"sub": "1", "perfil": "admin", "iss": JWT_EMISSOR, "iat": agora, "exp": agora + timedelta(hours=1)},
                       "segredo-de-outra-pessoa-com-mais-de-32-caracteres", algorithm="HS256")
    assert cliente.get("/ativos", headers={"Authorization": f"Bearer {falso}"}).status_code == 401


def test_token_com_perfil_inventado(cliente):
    from helpdesk_comum.config import jwt_segredo
    agora = datetime.now(timezone.utc)
    falso = jwt.encode({"sub": "1", "perfil": "superusuario", "iss": JWT_EMISSOR, "iat": agora,
                        "exp": agora + timedelta(hours=1)}, jwt_segredo(), algorithm="HS256")
    assert cliente.get("/ativos", headers={"Authorization": f"Bearer {falso}"}).status_code == 401


def test_saude(cliente):
    assert cliente.get("/saude").json() == {"status": "ok", "servico": "inventario"}
