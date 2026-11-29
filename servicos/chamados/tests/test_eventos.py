"""Eventos na caixa de saída (outbox) e publicação na fila."""
import json

from app.eventos import FILA, Publicador
from app.modelos import EventoPendente
from tests.test_chamados import abrir


def eventos(sessao):
    with sessao() as db:
        return [(e.tipo, json.loads(e.dados)) for e in db.query(EventoPendente).order_by(EventoPendente.id)]


def test_fluxo_gera_os_tres_eventos(cliente, contas, ativo, sessao):
    cid = abrir(cliente, contas, ativo).json()["id"]
    tec = contas["carla"]["headers"]
    cliente.patch(f"/chamados/{cid}/atribuir", headers=tec, json={"tecnico_id": 4})
    cliente.patch(f"/chamados/{cid}/status", headers=tec, json={"status": "resolvido"})
    tipos = [t for t, _ in eventos(sessao)]
    assert tipos == ["ChamadoAberto", "ChamadoAtribuido", "ChamadoResolvido"]
    _, dados = eventos(sessao)[1]
    assert dados["chamado_id"] == cid and dados["tecnico_id"] == 4 and dados["solicitante_id"] == 2


def test_chamado_recusado_nao_gera_evento(cliente, contas, ativo, sessao):
    abrir(cliente, contas, ativo, ativo_id=999)
    assert eventos(sessao) == []


class RedisFalso:
    def __init__(self, falhar=False):
        self.falhar = falhar
        self.mensagens = []

    def xadd(self, fila, campos, **_):
        if self.falhar:
            raise ConnectionError("fila fora do ar")
        self.mensagens.append((fila, campos))


def test_publicador_envia_e_marca_como_publicado(cliente, contas, ativo, sessao):
    abrir(cliente, contas, ativo)
    fila = RedisFalso()
    publicador = Publicador(sessao, cliente_redis=fila)
    assert publicador.publicar_pendentes() == 1
    assert fila.mensagens[0][0] == FILA and fila.mensagens[0][1]["tipo"] == "ChamadoAberto"
    assert publicador.publicar_pendentes() == 0  # não reenvia


def test_fila_fora_do_ar_nao_impede_abrir_chamado(cliente, contas, ativo, sessao):
    publicador = Publicador(sessao, cliente_redis=RedisFalso(falhar=True))
    assert abrir(cliente, contas, ativo).status_code == 201
    try:
        publicador.publicar_pendentes()
    except ConnectionError:
        pass
    # o evento continua guardado, esperando a fila voltar
    assert cliente.get("/saude").json()["detalhes"]["eventos_aguardando_fila"] == 1
