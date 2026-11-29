"""Configurações do serviço de Notificações."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./notificacoes.db")
REDIS_URL = os.getenv("REDIS_URL", "")

# Grupo de consumidores do Redis Stream: cada evento é entregue a um só membro do grupo,
# e o Redis lembra até onde o grupo já leu (os eventos não se perdem se o serviço cair).
GRUPO = os.getenv("GRUPO_CONSUMIDORES", "notificacoes")
CONSUMIDOR = os.getenv("NOME_CONSUMIDOR", "notificacoes-1")
