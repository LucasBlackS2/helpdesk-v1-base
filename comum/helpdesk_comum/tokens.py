"""Criação e validação dos tokens JWT.

Só o serviço de Usuários *cria* tokens (é ele que confere a senha).
Todos os serviços *conferem* tokens, sem precisar perguntar nada a ninguém:
a assinatura prova que o token foi emitido pelo serviço de Usuários.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from helpdesk_comum.config import JWT_ALGORITMO, JWT_EMISSOR, TOKEN_MINUTOS, jwt_segredo

PERFIS = ("solicitante", "tecnico", "admin")


class TokenInvalido(Exception):
    pass


@dataclass(frozen=True)
class DadosDoToken:
    usuario_id: int
    perfil: str


def criar(usuario_id: int, perfil: str) -> tuple[str, datetime]:
    agora = datetime.now(timezone.utc)
    expira = agora + timedelta(minutes=TOKEN_MINUTOS)
    dados = {"sub": str(usuario_id), "perfil": perfil, "iat": agora, "exp": expira, "iss": JWT_EMISSOR}
    return jwt.encode(dados, jwt_segredo(), algorithm=JWT_ALGORITMO), expira


def ler(token: str) -> DadosDoToken:
    """Devolve quem é o dono do token, ou lança TokenInvalido."""
    try:
        dados = jwt.decode(
            token, jwt_segredo(), algorithms=[JWT_ALGORITMO], issuer=JWT_EMISSOR,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        usuario_id = int(dados["sub"])
    except (jwt.PyJWTError, ValueError, TypeError) as erro:
        raise TokenInvalido() from erro
    perfil = dados.get("perfil")
    if perfil not in PERFIS or usuario_id <= 0:
        raise TokenInvalido()
    return DadosDoToken(usuario_id=usuario_id, perfil=perfil)
