"""Testes de segurança do serviço de Usuários (o único que faz login e emite tokens)."""
from datetime import datetime, timedelta, timezone

import jwt

from app import config
from app.modelos import Usuario
from helpdesk_comum.config import JWT_EMISSOR, jwt_segredo
from tests.conftest import SENHA


def test_rotas_exigem_login(cliente, contas):
    for metodo, rota in [("get", "/usuarios"), ("get", "/usuarios/1"), ("post", "/usuarios"), ("get", "/auth/eu")]:
        assert getattr(cliente, metodo)(rota).status_code == 401, rota


def test_login_com_senha_errada(cliente, contas):
    r = cliente.post("/auth/login", json={"email": "ana@x.com", "senha": "errada123"})
    assert r.status_code == 401 and r.json()["detail"] == "E-mail ou senha inválidos."


def test_login_com_email_inexistente_tem_a_mesma_mensagem(cliente, contas):
    r = cliente.post("/auth/login", json={"email": "ninguem@x.com", "senha": "errada123"})
    assert r.status_code == 401 and r.json()["detail"] == "E-mail ou senha inválidos."


def test_bloqueio_apos_varias_senhas_erradas(cliente, contas):
    for _ in range(config.LOGIN_MAX_FALHAS):
        cliente.post("/auth/login", json={"email": "ana@x.com", "senha": "errada123"})
    # mesmo com a senha certa, fica bloqueado por um tempo
    assert cliente.post("/auth/login", json={"email": "ana@x.com", "senha": SENHA}).status_code == 429


def test_token_adulterado(cliente, contas):
    token = contas["ana"]["headers"]["Authorization"] + "x"
    assert cliente.get("/auth/eu", headers={"Authorization": token}).status_code == 401


def _token(segredo, sub, algoritmo="HS256", horas=1, perfil="admin"):
    agora = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(sub), "perfil": perfil, "iss": JWT_EMISSOR, "iat": agora,
                       "exp": agora + timedelta(hours=horas)}, segredo, algorithm=algoritmo)


def test_token_assinado_com_outro_segredo(cliente, contas):
    falso = _token("segredo-de-outra-pessoa-com-mais-de-32-caracteres", contas["admin"]["id"])
    assert cliente.get("/auth/eu", headers={"Authorization": f"Bearer {falso}"}).status_code == 401


def test_token_sem_assinatura_alg_none(cliente, contas):
    falso = _token(None, contas["admin"]["id"], algoritmo="none")
    assert cliente.get("/auth/eu", headers={"Authorization": f"Bearer {falso}"}).status_code == 401


def test_token_expirado(cliente, contas):
    vencido = _token(jwt_segredo(), contas["ana"]["id"], horas=-1)
    assert cliente.get("/auth/eu", headers={"Authorization": f"Bearer {vencido}"}).status_code == 401


def test_token_de_usuario_desativado_e_recusado(cliente, contas, sessao):
    with sessao() as db:
        u = db.query(Usuario).filter_by(email="ana@x.com").one()
        u.ativo = False
        db.commit()
    assert cliente.get("/auth/eu", headers=contas["ana"]["headers"]).status_code == 401


def test_senha_guardada_com_hash(sessao, contas):
    with sessao() as db:
        u = db.query(Usuario).filter_by(email="ana@x.com").one()
        assert SENHA not in u.senha_hash and u.senha_hash.startswith("scrypt$")


def test_senha_fraca_e_recusada(cliente, contas):
    r = cliente.post("/usuarios", headers=contas["admin"]["headers"],
                     json={"nome": "Eva", "email": "eva@x.com", "perfil": "solicitante", "senha": "abcdefgh"})
    assert r.status_code == 422


def test_solicitante_nao_cria_usuario(cliente, contas):
    r = cliente.post("/usuarios", headers=contas["ana"]["headers"],
                     json={"nome": "Eva", "email": "eva@x.com", "perfil": "admin", "senha": "Forte1234"})
    assert r.status_code == 403


def test_requisicao_grande_demais(cliente, contas):
    corpo = '{"nome": "' + "x" * 70000 + '"}'
    r = cliente.post("/usuarios", headers={**contas["admin"]["headers"], "Content-Type": "application/json"}, content=corpo)
    assert r.status_code == 413


def test_cabecalhos_de_seguranca_e_rastreio(cliente):
    r = cliente.get("/saude", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-request-id"] == "abc-123"
    # id de rastreio com caracteres estranhos é trocado por um novo
    assert cliente.get("/saude", headers={"X-Request-ID": "<script>"}).headers["x-request-id"] != "<script>"
