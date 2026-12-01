"""Só para o modo sem Docker (rodar_local.py): faz o papel do Redis.

Lê os eventos ainda não publicados na caixa de saída do serviço de Chamados
e entrega cada um ao serviço de Notificações, usando o mesmo processar_evento
que o consumidor do Redis usa. Roda com a pasta servicos/notificacoes como atual.
"""
import os
import sqlite3
import sys
import time
from datetime import datetime

sys.path.insert(0, os.getcwd())
from app import servico  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402

BANCO_CHAMADOS = os.environ["BANCO_CHAMADOS"]
Base.metadata.create_all(engine)
print(">> repasse de eventos (modo local, sem Redis) ativo", flush=True)

while True:
    try:
        con = sqlite3.connect(BANCO_CHAMADOS, timeout=10)
        linhas = con.execute("SELECT id, evento_id, tipo, dados, criado_em FROM eventos_pendentes "
                             "WHERE publicado_em IS NULL ORDER BY id LIMIT 100").fetchall()
        for ident, evento_id, tipo, dados, criado_em in linhas:
            with SessionLocal() as db:
                servico.processar_evento(db, {"evento_id": evento_id, "tipo": tipo, "dados": dados,
                                              "ocorrido_em": str(criado_em)})
            con.execute("UPDATE eventos_pendentes SET publicado_em = ? WHERE id = ?",
                        (datetime.now().isoformat(sep=" "), ident))
            con.commit()
        con.close()
    except sqlite3.OperationalError:
        pass  # o Chamados ainda não criou o banco
    time.sleep(1)
