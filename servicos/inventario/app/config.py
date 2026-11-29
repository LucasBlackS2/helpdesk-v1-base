"""Configurações do serviço de Inventário."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./inventario.db")
DADOS_EXEMPLO = os.getenv("DADOS_EXEMPLO", "1") == "1"
