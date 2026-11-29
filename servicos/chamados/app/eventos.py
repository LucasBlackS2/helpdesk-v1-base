"""Eventos de domínio do serviço de Chamados (bônus do desafio).

Fluxo:  serviço de Chamados → tabela eventos_pendentes (mesma transação)
        → Publicador (segundo plano) → Redis Stream "helpdesk:eventos"
        → serviço de Notificações (grupo de consumidores)

O serviço de Chamados não sabe quem vai ouvir os eventos nem que mensagem
será enviada: ele só conta o que aconteceu. Quem decide o aviso é o serviço
de Notificações. Se Notificações (ou a própria fila) cair, os chamados
continuam sendo abertos normalmente.

A entrega é "pelo menos uma vez": um evento pode, raramente, ser publicado
duas vezes (por exemplo, se o serviço cair entre publicar e marcar como
publicado). Por isso cada evento leva um `evento_id` único e o consumidor
ignora repetidos (consumidor idempotente).
"""
import json
import logging
import threading
import uuid
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.modelos import EventoPendente

log = logging.getLogger("helpdesk.eventos")

FILA = "helpdesk:eventos"
TAMANHO_MAXIMO_FILA = 10_000


def registrar(db: Session, tipo: str, dados: dict) -> None:
    """Adiciona o evento à sessão. Ele é gravado no mesmo commit da mudança do chamado."""
    db.add(EventoPendente(
        evento_id=uuid.uuid4().hex, tipo=tipo, dados=json.dumps(dados, default=str, ensure_ascii=False),
        criado_em=datetime.now(),
    ))


def contar_pendentes(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(EventoPendente).where(EventoPendente.publicado_em.is_(None))) or 0


class Publicador:
    """Lê a caixa de saída e publica os eventos na fila, em segundo plano."""

    def __init__(self, fabrica_de_sessao: Callable[[], Session], cliente_redis=None):
        if cliente_redis is None:
            import redis

            cliente_redis = redis.Redis.from_url(config.REDIS_URL, socket_timeout=2, socket_connect_timeout=2)
        self._redis = cliente_redis
        self._fabrica = fabrica_de_sessao
        self._parar = threading.Event()
        self._acordar = threading.Event()
        self._thread: threading.Thread | None = None

    def publicar_pendentes(self, limite: int = 100) -> int:
        """Publica o que estiver pendente e devolve quantos eventos foram enviados."""
        enviados = 0
        with self._fabrica() as db:
            consulta = (select(EventoPendente).where(EventoPendente.publicado_em.is_(None))
                        .order_by(EventoPendente.id).limit(limite))
            for evento in db.scalars(consulta).all():
                self._redis.xadd(FILA, {
                    "evento_id": evento.evento_id, "tipo": evento.tipo, "dados": evento.dados,
                    "ocorrido_em": evento.criado_em.isoformat(),
                }, maxlen=TAMANHO_MAXIMO_FILA, approximate=True)
                evento.publicado_em = datetime.now()
                db.commit()
                enviados += 1
        if enviados:
            log.info("%s evento(s) publicados na fila %s", enviados, FILA)
        return enviados

    def avisar(self) -> None:
        """Acorda o publicador na hora (sem esperar o intervalo)."""
        self._acordar.set()

    def _laco(self) -> None:
        while not self._parar.is_set():
            try:
                self.publicar_pendentes()
            except Exception as erro:  # noqa: BLE001 - fila fora do ar não pode derrubar o serviço
                log.warning("Fila de eventos indisponível (%s). Os eventos ficam guardados e serão reenviados.",
                            type(erro).__name__)
            self._acordar.wait(config.PUBLICADOR_INTERVALO_SEGUNDOS)
            self._acordar.clear()

    def iniciar(self) -> None:
        self._thread = threading.Thread(target=self._laco, name="publicador-de-eventos", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        self._acordar.set()
        if self._thread:
            self._thread.join(timeout=5)


_publicador: Publicador | None = None


def iniciar_publicador(fabrica_de_sessao: Callable[[], Session]) -> None:
    global _publicador
    if not config.REDIS_URL:
        log.info("REDIS_URL não definido: eventos ficam guardados na caixa de saída.")
        return
    _publicador = Publicador(fabrica_de_sessao)
    _publicador.iniciar()


def parar_publicador() -> None:
    global _publicador
    if _publicador:
        _publicador.parar()
        _publicador = None


def avisar_publicador() -> None:
    if _publicador:
        _publicador.avisar()
