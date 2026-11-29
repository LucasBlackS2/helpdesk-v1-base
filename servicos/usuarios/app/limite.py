"""Limite de tentativas de login.

No monólito o contador ficava na memória do processo. Com microsserviços,
o serviço de Usuários pode ter várias réplicas, e cada uma teria o seu próprio
contador (um atacante poderia distribuir as tentativas entre elas).
Por isso, quando REDIS_URL está definido, o contador fica no Redis, que é
compartilhado. Se o Redis cair, o serviço volta a contar na memória
(o login continua funcionando e protegido, só que por réplica).
"""
import hashlib
import logging
import time
from collections import defaultdict
from threading import Lock

from app.config import LOGIN_JANELA_SEGUNDOS, LOGIN_MAX_FALHAS, REDIS_URL

log = logging.getLogger("helpdesk.limite")


class LimiteEmMemoria:
    def __init__(self) -> None:
        self._falhas: dict[str, list[float]] = defaultdict(list)
        self._trava = Lock()

    def _recentes(self, chave: str, agora: float) -> list[float]:
        self._falhas[chave] = [t for t in self._falhas[chave] if agora - t < LOGIN_JANELA_SEGUNDOS]
        return self._falhas[chave]

    def bloqueado(self, chave: str) -> bool:
        with self._trava:
            return len(self._recentes(chave, time.monotonic())) >= LOGIN_MAX_FALHAS

    def registrar_falha(self, chave: str) -> None:
        with self._trava:
            agora = time.monotonic()
            self._recentes(chave, agora).append(agora)

    def limpar(self, chave: str) -> None:
        with self._trava:
            self._falhas.pop(chave, None)

    def limpar_tudo(self) -> None:
        with self._trava:
            self._falhas.clear()


class LimiteNoRedis:
    def __init__(self, url: str, reserva: LimiteEmMemoria) -> None:
        import redis  # importado só quando usado

        self._erro = redis.RedisError
        self._redis = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
        self._reserva = reserva

    @staticmethod
    def _chave(chave: str) -> str:
        # Guarda só um resumo (hash): o Redis não fica com e-mails e IPs em texto
        return "login:falhas:" + hashlib.sha256(chave.encode()).hexdigest()

    def bloqueado(self, chave: str) -> bool:
        try:
            valor = self._redis.get(self._chave(chave))
            return valor is not None and int(valor) >= LOGIN_MAX_FALHAS
        except self._erro:
            log.warning("Redis indisponível; usando o limite em memória.")
            return self._reserva.bloqueado(chave)

    def registrar_falha(self, chave: str) -> None:
        try:
            k = self._chave(chave)
            pipe = self._redis.pipeline()
            pipe.incr(k)
            pipe.expire(k, LOGIN_JANELA_SEGUNDOS)
            pipe.execute()
        except self._erro:
            self._reserva.registrar_falha(chave)

    def limpar(self, chave: str) -> None:
        self._reserva.limpar(chave)
        try:
            self._redis.delete(self._chave(chave))
        except self._erro:
            pass

    def limpar_tudo(self) -> None:
        self._reserva.limpar_tudo()


_memoria = LimiteEmMemoria()
_limite: LimiteEmMemoria | LimiteNoRedis = LimiteNoRedis(REDIS_URL, _memoria) if REDIS_URL else _memoria


def bloqueado(chave: str) -> bool:
    return _limite.bloqueado(chave)


def registrar_falha(chave: str) -> None:
    _limite.registrar_falha(chave)


def limpar(chave: str) -> None:
    _limite.limpar(chave)


def limpar_tudo() -> None:
    _limite.limpar_tudo()
