import json

from app import servico
from app.consumidor import FILA, FILA_DE_FALHAS, Consumidor
from tests.conftest import cabecalho


def evento(evento_id="e1", tipo="ChamadoAberto", **dados):
    base = {"chamado_id": 7, "solicitante_id": 2, "tecnico_id": None, "prazo_sla": "2026-11-30T18:00:00"}
    return {"evento_id": evento_id, "tipo": tipo, "dados": json.dumps({**base, **dados}),
            "ocorrido_em": "2026-11-30T10:00:00"}


def test_cada_evento_vira_o_aviso_certo(sessao):
    with sessao() as db:
        a = servico.processar_evento(db, evento("e1", "ChamadoAberto"))
        b = servico.processar_evento(db, evento("e2", "ChamadoAtribuido", tecnico_id=4))
        c = servico.processar_evento(db, evento("e3", "ChamadoResolvido"))
    assert (a.destinatario_id, a.mensagem) == (2, "Seu chamado #7 foi aberto. Prazo: 30/11 18:00.")
    assert (b.destinatario_id, b.mensagem) == (4, "O chamado #7 foi atribuído a você.")
    assert c.destinatario_id == 2 and "resolvido" in c.mensagem


def test_evento_repetido_e_ignorado(sessao):
    with sessao() as db:
        assert servico.processar_evento(db, evento("e1")) is not None
        assert servico.processar_evento(db, evento("e1")) is None
        assert len(servico.listar(db, 2)) == 1


def test_evento_desconhecido_nao_gera_aviso(sessao):
    with sessao() as db:
        assert servico.processar_evento(db, evento("e9", "ChamadoComentado")) is None


def test_cada_um_ve_so_as_proprias(cliente, sessao):
    with sessao() as db:
        servico.processar_evento(db, evento("e1"))
    assert len(cliente.get("/notificacoes", headers=cabecalho(2, "solicitante")).json()) == 1
    assert cliente.get("/notificacoes", headers=cabecalho(3, "solicitante")).json() == []


def test_exige_login(cliente):
    assert cliente.get("/notificacoes").status_code == 401
    assert cliente.get("/notificacoes", headers={"Authorization": "Bearer abc"}).status_code == 401


def test_saude(cliente):
    r = cliente.get("/saude").json()
    assert r["status"] == "ok" and r["detalhes"]["fila"] == "desconectada"


class RedisFalso:
    """Imita o pedaço do Redis Streams que o consumidor usa."""

    def __init__(self, mensagens):
        self.mensagens = mensagens
        self.confirmadas = []
        self.falhas = []

    def xgroup_create(self, *a, **k):
        raise Exception("BUSYGROUP Consumer Group name already exists")

    def xreadgroup(self, grupo, consumidor, filas, count=None, block=None):
        lote, self.mensagens = self.mensagens, []
        return [[FILA, lote]] if lote else []

    def xack(self, fila, grupo, mensagem_id):
        self.confirmadas.append(mensagem_id)

    def xadd(self, fila, campos, **_):
        self.falhas.append((fila, campos))


def test_consumidor_grava_e_confirma(sessao):
    redis = RedisFalso([("1-0", evento("e1")), ("2-0", evento("e2", "ChamadoAtribuido", tecnico_id=4))])
    assert Consumidor(sessao, cliente_redis=redis).processar_lote() == 2
    assert redis.confirmadas == ["1-0", "2-0"]
    with sessao() as db:
        assert len(servico.listar(db, 4)) == 1


def test_evento_com_defeito_vai_para_a_fila_de_falhas(sessao):
    redis = RedisFalso([("1-0", {"evento_id": "e1", "tipo": "ChamadoAberto", "dados": "{json quebrado"})])
    Consumidor(sessao, cliente_redis=redis).processar_lote()
    assert redis.confirmadas == ["1-0"]  # não trava a fila
    assert redis.falhas[0][0] == FILA_DE_FALHAS
