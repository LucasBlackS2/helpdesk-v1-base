"""Erros de negócio e de integração, com a mesma resposta HTTP em todos os serviços."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class NaoEncontrado(Exception):
    """O recurso pedido não existe (ou o usuário não pode vê-lo)."""


class RegraDeNegocio(Exception):
    """A operação viola uma regra do sistema."""


class SemPermissao(Exception):
    """O usuário está logado, mas não pode fazer esta operação."""


class ServicoIndisponivel(Exception):
    """Outro serviço necessário está fora do ar, lento demais ou com o disjuntor aberto."""


class FalhaDeIntegracao(Exception):
    """Outro serviço respondeu algo inesperado (por exemplo, recusou o token repassado)."""


def _resposta(status: int, erro: Exception, **cabecalhos: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": str(erro)}, headers=cabecalhos or None)


def registrar_tratadores(app: FastAPI) -> None:
    app.add_exception_handler(NaoEncontrado, lambda r, e: _resposta(404, e))
    app.add_exception_handler(RegraDeNegocio, lambda r, e: _resposta(422, e))
    app.add_exception_handler(SemPermissao, lambda r, e: _resposta(403, e))
    # 503 + Retry-After: o cliente sabe que é temporário e quando tentar de novo
    app.add_exception_handler(ServicoIndisponivel, lambda r, e: _resposta(503, e, **{"Retry-After": "15"}))
    app.add_exception_handler(FalhaDeIntegracao, lambda r, e: _resposta(502, e))

    try:  # só os serviços com banco têm SQLAlchemy instalado
        from sqlalchemy.exc import IntegrityError
    except ImportError:
        return

    def tratar_conflito(request: Request, erro: IntegrityError):
        # Não expõe detalhes do banco na resposta
        return JSONResponse(status_code=409, content={"detail": "O registro conflita com outro já existente."})

    app.add_exception_handler(IntegrityError, tratar_conflito)
