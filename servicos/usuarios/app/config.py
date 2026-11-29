"""Configurações do serviço de Usuários."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./usuarios.db")

# Fila/armazenamento compartilhado (opcional). Usado no limite de tentativas de login,
# para que o bloqueio valha mesmo com várias instâncias do serviço.
REDIS_URL = os.getenv("REDIS_URL", "")

# Proteção contra tentativas de adivinhar senhas
LOGIN_MAX_FALHAS = int(os.getenv("LOGIN_MAX_FALHAS", "5"))
LOGIN_JANELA_SEGUNDOS = int(os.getenv("LOGIN_JANELA_SEGUNDOS", "300"))

DADOS_EXEMPLO = os.getenv("DADOS_EXEMPLO", "1") == "1"
SENHA_EXEMPLO = os.getenv("SENHA_EXEMPLO", "Helpdesk2026")
