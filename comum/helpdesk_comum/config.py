"""Configurações de segurança compartilhadas, lidas das variáveis de ambiente."""
import logging
import os
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("helpdesk")

JWT_ALGORITMO = "HS256"
JWT_EMISSOR = "helpdesk-ti"
TOKEN_MINUTOS = int(os.getenv("TOKEN_MINUTOS", "60"))
TAMANHO_MINIMO_SEGREDO = 32

# Tamanho máximo do corpo de uma requisição (em bytes)
TAMANHO_MAXIMO_REQUISICAO = 64 * 1024

DOCS_ATIVA = os.getenv("DOCS", "1") == "1"


class ConfiguracaoInvalida(RuntimeError):
    """O serviço não pode subir com esta configuração."""


@lru_cache
def jwt_segredo() -> str:
    """Segredo que assina e confere os tokens.

    No monólito, sem JWT_SEGREDO era gerado um segredo aleatório. Em microsserviços
    isso quebraria o sistema: cada serviço teria um segredo diferente e nenhum
    aceitaria o token do outro. Por isso a ordem é:

    1. a variável JWT_SEGREDO (vinda do .env);
    2. o arquivo indicado em JWT_SEGREDO_ARQUIVO, gerado uma única vez pelo
       contêiner `segredos` do docker-compose e compartilhado só para leitura;
    3. se nenhum existir, o serviço se recusa a subir (falha segura).
    """
    segredo = os.getenv("JWT_SEGREDO", "").strip()
    if len(segredo) >= TAMANHO_MINIMO_SEGREDO:
        return segredo
    if segredo:
        log.warning("JWT_SEGREDO tem menos de %s caracteres e foi ignorado.", TAMANHO_MINIMO_SEGREDO)

    arquivo = Path(os.getenv("JWT_SEGREDO_ARQUIVO", "/run/segredos/jwt"))
    try:
        segredo = arquivo.read_text().strip()
    except OSError:
        segredo = ""
    if len(segredo) >= TAMANHO_MINIMO_SEGREDO:
        return segredo

    raise ConfiguracaoInvalida(
        "Segredo dos tokens não encontrado. Defina JWT_SEGREDO (mínimo 32 caracteres) no .env "
        "ou suba pelo docker compose, que gera o segredo automaticamente."
    )
