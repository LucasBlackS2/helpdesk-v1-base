"""Consome os eventos de chamados do Redis Stream, em segundo plano.

- Usa um grupo de consumidores: o Redis guarda até onde já foi lido.
  Se este serviço cair, os eventos esperam na fila e são lidos quando ele voltar.
- Só confirma (XACK) depois de gravar o aviso no banco.
- Evento com defeito (por exemplo, JSON inválido) não trava a fila: vai para
  a fila de falhas "helpdesk:eventos:falhas" (dead letter) para análise.
"""
import logging
import threading
from collections.abc import Callable

from sqlalchemy.orm import Session

from app import config, servico

log = logging.getLogger("helpdesk.consumidor")

FILA = "helpdesk:eventos"
FILA_DE_FALHAS = "helpdesk:eventos:falhas"


class Consumidor:
    def __init__(self, fabrica_de_sessao: Callable[[], Session], cliente_redis=None):
        if cliente_redis is None:
            import redis

            cliente_redis = redis.Redis.from_url(config.REDIS_URL, decode_responses=True,
                                                 socket_timeout=10, socket_connect_timeout=2)
        self._redis = cliente_redis
        self._fabrica = fabrica_de_sessao
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._grupo_pronto = False
        self.conectado = False

    def garantir_grupo(self) -> None:
        if self._grupo_pronto:
            return
        try:
            self._redis.xgroup_create(FILA, config.GRUPO, id="0", mkstream=True)
        except Exception as erro:  # noqa: BLE001
            if "BUSYGROUP" not in str(erro):  # o grupo já existe: tudo certo
                raise
        self._grupo_pronto = True

    def processar_lote(self, inicio: str = ">", bloquear_ms: int | None = 2000) -> int:
        """Lê e processa um lote. inicio=">" lê eventos novos; "0" relê os pendentes deste consumidor."""
        self.garantir_grupo()
        resposta = self._redis.xreadgroup(config.GRUPO, config.CONSUMIDOR, {FILA: inicio}, count=50, block=bloquear_ms)
        self.conectado = True
        processados = 0
        for _fila, mensagens in resposta or []:
            for mensagem_id, campos in mensagens:
                if not campos:  # pendente que já foi apagado da fila
                    self._redis.xack(FILA, config.GRUPO, mensagem_id)
                    continue
                try:
                    with self._fabrica() as db:
                        aviso = servico.processar_evento(db, campos)
                    if aviso:
                        log.info("Aviso %s para o usuário %s (evento %s)", aviso.tipo, aviso.destinatario_id, aviso.evento_id)
                except Exception:  # noqa: BLE001
                    log.exception("Evento %s com defeito; enviado para %s", mensagem_id, FILA_DE_FALHAS)
                    self._redis.xadd(FILA_DE_FALHAS, {**campos, "mensagem_original": str(mensagem_id)}, maxlen=1000, approximate=True)
                self._redis.xack(FILA, config.GRUPO, mensagem_id)
                processados += 1
        return processados

    def _laco(self) -> None:
        pendentes_relidos = False
        while not self._parar.is_set():
            try:
                if not pendentes_relidos:
                    # ao (re)iniciar, primeiro termina o que ficou lido e não confirmado
                    self.processar_lote("0", bloquear_ms=None)
                    pendentes_relidos = True
                self.processar_lote(">", 2000)
            except Exception as erro:  # noqa: BLE001 - fila fora do ar não derruba o serviço
                self.conectado = False
                log.warning("Fila de eventos indisponível (%s). Tentando de novo em 3 s.", type(erro).__name__)
                self._parar.wait(3)

    def iniciar(self) -> None:
        self._thread = threading.Thread(target=self._laco, name="consumidor-de-eventos", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        if self._thread:
            self._thread.join(timeout=5)
