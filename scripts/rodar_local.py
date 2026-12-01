"""Roda o HelpDesk SEM Docker, direto no computador (Windows, Linux ou Mac).

Uso:  python scripts/rodar_local.py          -> sobe os 5 serviços e abre a tela
      python scripts/rodar_local.py testes   -> roda os testes de todos os serviços

Na primeira vez, cria um ambiente virtual (.venv-local) e instala as dependências.
Cada serviço roda num processo próprio e numa porta própria, com o próprio banco SQLite:

    gateway 8000 · usuarios 8001 · inventario 8002 · chamados 8003 · notificacoes 8004

Sem Docker não há Redis: um "repasse" local lê a caixa de saída do Chamados e entrega
os eventos ao serviço de Notificações (mesmo código de processar_evento).
O jeito oficial de rodar continua sendo:  docker compose up --build
"""
import os
import secrets
import subprocess
import sys
import time
import venv
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VENV = RAIZ / ".venv-local"
DADOS = Path(os.getenv("HELPDESK_DADOS", str(RAIZ / "dados-local")))
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PORTAS = {"gateway": 8000, "usuarios": 8001, "inventario": 8002, "chamados": 8003, "notificacoes": 8004}


def preparar_ambiente() -> None:
    if not PY.exists():
        print(">> Criando o ambiente virtual .venv-local ...")
        venv.create(VENV, with_pip=True)
    marca = VENV / ".instalado"
    reqs = sorted(RAIZ.glob("servicos/*/requirements-dev.txt"))
    if not marca.exists() or any(r.stat().st_mtime > marca.stat().st_mtime for r in reqs):
        print(">> Instalando as dependências (só na primeira vez, pode levar alguns minutos) ...")
        subprocess.run([str(PY), "-m", "pip", "install", "-q", "--upgrade", "pip"], check=True)
        for r in reqs:
            subprocess.run([str(PY), "-m", "pip", "install", "-q", "-r", str(r)], check=True, cwd=r.parent)
        marca.write_text("ok")


def ambiente_base() -> dict:
    DADOS.mkdir(exist_ok=True)
    arquivo = DADOS / "jwt-segredo.txt"
    if not arquivo.exists():
        arquivo.write_text(secrets.token_urlsafe(48))
    env = dict(os.environ)
    env.update({
        "PYTHONPATH": str(RAIZ / "comum"),
        "PYTHONUTF8": "1",
        "JWT_SEGREDO": arquivo.read_text().strip(),
        "USUARIOS_URL": f"http://127.0.0.1:{PORTAS['usuarios']}",
        "INVENTARIO_URL": f"http://127.0.0.1:{PORTAS['inventario']}",
        "CHAMADOS_URL": f"http://127.0.0.1:{PORTAS['chamados']}",
        "NOTIFICACOES_URL": f"http://127.0.0.1:{PORTAS['notificacoes']}",
        "REDIS_URL": "",
    })
    return env


def banco(nome: str) -> str:
    return "sqlite:///" + (DADOS / f"{nome}.db").as_posix()


def testes() -> int:
    env = ambiente_base()
    # Os testes usam os próprios valores (serviços simulados): nada do modo local
    for chave in ("JWT_SEGREDO", "DATABASE_URL", "USUARIOS_URL", "INVENTARIO_URL", "CHAMADOS_URL", "NOTIFICACOES_URL", "REDIS_URL"):
        env.pop(chave, None)
    falhas = 0
    for servico in PORTAS:
        print(f"\n===== Testes: {servico} =====", flush=True)
        r = subprocess.run([str(PY), "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=RAIZ / "servicos" / servico, env=env)
        falhas += r.returncode != 0
    print("\nRESULTADO:", "TODOS OS TESTES PASSARAM" if not falhas else f"{falhas} serviço(s) com falha", flush=True)
    return falhas


def subir() -> None:
    env = ambiente_base()
    processos = []
    for servico, porta in PORTAS.items():
        e = dict(env)
        if servico != "gateway":
            e["DATABASE_URL"] = banco(servico)
        processos.append(subprocess.Popen(
            [str(PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(porta)],
            cwd=RAIZ / "servicos" / servico, env=e))
        print(f">> {servico} na porta {porta}")
        time.sleep(1.5)
    e = dict(env, DATABASE_URL=banco("notificacoes"), BANCO_CHAMADOS=str(DADOS / "chamados.db"))
    processos.append(subprocess.Popen([str(PY), str(RAIZ / "scripts" / "repasse_local.py")],
                                      cwd=RAIZ / "servicos" / "notificacoes", env=e))
    time.sleep(2)
    print("\n>> Tudo no ar: http://localhost:8000   (feche esta janela ou aperte Ctrl+C para parar)")
    print(">> Contas: carla@empresa.com / ana@empresa.com / admin@empresa.com  ·  senha Helpdesk2026\n")
    if os.getenv("HELPDESK_SEM_NAVEGADOR") != "1":
        webbrowser.open("http://localhost:8000")
    try:
        while all(p.poll() is None for p in processos):
            time.sleep(1)
        print("!! Um dos serviços parou. Veja a mensagem de erro acima.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in processos:
            p.terminate()


if __name__ == "__main__":
    preparar_ambiente()
    sys.exit(testes() if "testes" in sys.argv else subir())
