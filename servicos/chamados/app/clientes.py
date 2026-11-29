"""Clientes HTTP para os serviços de Usuários e Inventário.

No monólito, `usuarios.obter_tecnico(...)` era uma chamada de função: nunca
falhava por causa da rede. Agora é uma chamada HTTP, que pode demorar ou
falhar. Por isso, cada chamada tem:

- **timeout**: nunca espera mais que TIMEOUT_SEGUNDOS;
- **nova tentativa**: se a conexão falhar, tenta mais uma vez (falhas de rede rápidas);
- **disjuntor** (circuit breaker): após várias falhas seguidas, para de tentar por
  alguns segundos e responde 503 na hora, aliviando o serviço que está com problema;
- **token repassado**: o serviço chamado confere o token do próprio usuário;
- **id de rastreio repassado**: a mesma ação aparece com o mesmo id nos logs de todos.
"""
import logging
import threading
import time
from collections.abc import Callable

import httpx

from app import config
from helpdesk_comum.erros import FalhaDeIntegracao, NaoEncontrado, RegraDeNegocio, ServicoIndisponivel
from helpdesk_comum.http import CABECALHO_RASTREIO, rastreio_atual

log = logging.getLogger("helpdesk.clientes")


class Disjuntor:
    """Circuit breaker simples: normal → aberto (após N falhas) → testando (após o tempo) → normal."""

    def __init__(self, falhas_para_abrir: int, segundos_aberto: float, relogio: Callable[[], float] = time.monotonic):
        self.falhas_para_abrir = falhas_para_abrir
        self.segundos_aberto = segundos_aberto
        self._relogio = relogio
        self._falhas = 0
        self._aberto_ate = 0.0
        self._trava = threading.Lock()

    @property
    def estado(self) -> str:
        with self._trava:
            if self._falhas < self.falhas_para_abrir:
                return "normal"
            return "aberto" if self._relogio() < self._aberto_ate else "testando"

    def permite(self) -> bool:
        with self._trava:
            return self._falhas < self.falhas_para_abrir or self._relogio() >= self._aberto_ate

    def registrar_sucesso(self) -> None:
        with self._trava:
            self._falhas = 0

    def registrar_falha(self) -> None:
        with self._trava:
            self._falhas += 1
            if self._falhas >= self.falhas_para_abrir:
                self._aberto_ate = self._relogio() + self.segundos_aberto


class ClienteDeServico:
    def __init__(self, nome: str, url_base: str, transporte: httpx.BaseTransport | None = None):
        self.nome = nome
        self.disjuntor = Disjuntor(config.DISJUNTOR_FALHAS, config.DISJUNTOR_SEGUNDOS)
        self._http = httpx.Client(
            base_url=url_base, transport=transporte,
            timeout=httpx.Timeout(config.TIMEOUT_SEGUNDOS, connect=config.TIMEOUT_CONEXAO_SEGUNDOS),
        )

    def _indisponivel(self) -> ServicoIndisponivel:
        return ServicoIndisponivel(f"O serviço de {self.nome} está indisponível no momento. Tente novamente em instantes.")

    def _enviar(self, caminho: str, cabecalhos: dict[str, str]) -> httpx.Response:
        try:
            return self._http.get(caminho, headers=cabecalhos)
        except httpx.ConnectError:
            time.sleep(0.2)  # uma nova tentativa para falhas de conexão (não para timeout)
            return self._http.get(caminho, headers=cabecalhos)

    def buscar(self, caminho: str, token: str) -> dict | None:
        """GET no outro serviço. Devolve o JSON, ou None se ele responder 404."""
        if not self.disjuntor.permite():
            log.warning("Disjuntor aberto para %s: respondendo 503 sem chamar.", self.nome)
            raise self._indisponivel()

        cabecalhos = {"Authorization": f"Bearer {token}"}
        if rastreio_atual():
            cabecalhos[CABECALHO_RASTREIO] = rastreio_atual()
        try:
            resposta = self._enviar(caminho, cabecalhos)
        except httpx.HTTPError as erro:  # timeout, conexão recusada, nome não encontrado...
            self.disjuntor.registrar_falha()
            log.warning("Falha ao chamar %s %s: %s", self.nome, caminho, type(erro).__name__)
            raise self._indisponivel() from erro

        if resposta.status_code >= 500:
            self.disjuntor.registrar_falha()
            log.warning("%s respondeu %s em %s", self.nome, resposta.status_code, caminho)
            raise self._indisponivel()

        self.disjuntor.registrar_sucesso()
        if resposta.status_code == 404:
            return None
        if resposta.status_code != 200:
            log.error("%s recusou %s com %s", self.nome, caminho, resposta.status_code)
            raise FalhaDeIntegracao(f"O serviço de {self.nome} recusou a consulta ({resposta.status_code}).")
        return resposta.json()


# ---------- clientes usados pelo serviço de Chamados ----------

_ENDERECOS = {"usuarios": ("Usuários", lambda: config.USUARIOS_URL), "inventario": ("Inventário", lambda: config.INVENTARIO_URL)}
_clientes: dict[str, ClienteDeServico] = {}
_transporte: httpx.BaseTransport | None = None
_trava = threading.Lock()


def configurar(transporte: httpx.BaseTransport | None = None) -> None:
    """Recria os clientes (os testes usam isto para simular os outros serviços)."""
    global _transporte
    with _trava:
        _transporte = transporte
        _clientes.clear()


def _cliente(chave: str) -> ClienteDeServico:
    with _trava:
        if chave not in _clientes:
            nome, url = _ENDERECOS[chave]
            _clientes[chave] = ClienteDeServico(nome, url(), _transporte)
        return _clientes[chave]


def obter_ativo(ativo_id: int, token: str) -> dict:
    dados = _cliente("inventario").buscar(f"/ativos/{ativo_id}", token)
    if dados is None:
        raise NaoEncontrado(f"Ativo {ativo_id} não encontrado.")
    return dados


def obter_tecnico(usuario_id: int, token: str) -> dict:
    dados = _cliente("usuarios").buscar(f"/usuarios/{usuario_id}", token)
    if dados is None:
        raise NaoEncontrado(f"Usuário {usuario_id} não encontrado.")
    if dados.get("perfil") != "tecnico":
        raise RegraDeNegocio(f"Usuário {usuario_id} não é técnico.")
    return dados


def estado_dos_disjuntores() -> dict[str, str]:
    return {chave: _cliente(chave).disjuntor.estado for chave in _ENDERECOS}
