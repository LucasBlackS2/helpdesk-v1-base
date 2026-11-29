"""Dependências do FastAPI para exigir login e perfil em qualquer serviço."""
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from helpdesk_comum import tokens

esquema = HTTPBearer(auto_error=False)

EQUIPE = ("tecnico", "admin")

NAO_AUTENTICADO = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Faça login para continuar.",
    headers={"WWW-Authenticate": "Bearer"},
)


@dataclass(frozen=True)
class UsuarioLogado:
    """Quem fez a requisição, segundo o token.

    Guarda também o próprio token, para ser repassado (cabeçalho Authorization)
    quando este serviço precisar chamar outro em nome do usuário.
    """
    id: int
    perfil: str
    token: str

    @property
    def eh_equipe(self) -> bool:
        return self.perfil in EQUIPE


def usuario_atual(credenciais: HTTPAuthorizationCredentials | None = Depends(esquema)) -> UsuarioLogado:
    if credenciais is None or credenciais.scheme.lower() != "bearer":
        raise NAO_AUTENTICADO from None
    try:
        dados = tokens.ler(credenciais.credentials)
    except tokens.TokenInvalido:
        raise NAO_AUTENTICADO from None
    return UsuarioLogado(id=dados.usuario_id, perfil=dados.perfil, token=credenciais.credentials)


def exigir_perfil(*perfis: str):
    """Libera a rota só para os perfis informados."""
    def verificar(usuario: UsuarioLogado = Depends(usuario_atual)) -> UsuarioLogado:
        if usuario.perfil not in perfis:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Você não tem permissão para esta ação.")
        return usuario
    return verificar
