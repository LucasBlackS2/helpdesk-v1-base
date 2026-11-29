"""Serviço de Usuários: contas, perfis e login (único serviço que emite tokens)."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import config, dados_exemplo
from app.database import Base, SessionLocal, engine, verificar
from app.rotas import auth, usuarios
from helpdesk_comum.aplicacao import criar_servico
from helpdesk_comum.config import jwt_segredo


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    jwt_segredo()  # falha logo ao subir se o segredo não estiver configurado
    Base.metadata.create_all(engine)
    if config.DADOS_EXEMPLO:
        with SessionLocal() as db:
            dados_exemplo.carregar(db)
    yield


app = criar_servico("usuarios", "HelpDesk TI · Serviço de Usuários", ciclo_de_vida, verificar)
app.include_router(auth)
app.include_router(usuarios)
