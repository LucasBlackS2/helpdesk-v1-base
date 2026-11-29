"""Configurações do serviço de Chamados."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./chamados.db")
DADOS_EXEMPLO = os.getenv("DADOS_EXEMPLO", "1") == "1"

# Dentro do Docker Compose, os serviços se chamam pelo nome, não por localhost
USUARIOS_URL = os.getenv("USUARIOS_URL", "http://usuarios:8000")
INVENTARIO_URL = os.getenv("INVENTARIO_URL", "http://inventario:8000")

# Tempo máximo de espera por outro serviço. Sem isso, um serviço travado
# deixaria o Chamados travado também (falha em cascata).
TIMEOUT_SEGUNDOS = float(os.getenv("TIMEOUT_SEGUNDOS", "2"))
TIMEOUT_CONEXAO_SEGUNDOS = float(os.getenv("TIMEOUT_CONEXAO_SEGUNDOS", "1"))

# Disjuntor (circuit breaker): depois de N falhas seguidas, para de chamar o
# serviço por alguns segundos e responde 503 na hora, sem esperar o timeout.
DISJUNTOR_FALHAS = int(os.getenv("DISJUNTOR_FALHAS", "3"))
DISJUNTOR_SEGUNDOS = float(os.getenv("DISJUNTOR_SEGUNDOS", "15"))

# Fila de eventos (Redis Streams). Vazio = eventos ficam guardados no banco até a fila existir.
REDIS_URL = os.getenv("REDIS_URL", "")
PUBLICADOR_INTERVALO_SEGUNDOS = float(os.getenv("PUBLICADOR_INTERVALO_SEGUNDOS", "2"))
