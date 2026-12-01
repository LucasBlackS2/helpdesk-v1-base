"""Teste de ponta a ponta do HelpDesk em microsserviços, sempre pelo gateway.

Uso (com o sistema no ar via `docker compose up --build -d`):

    python3 scripts/teste_ponta_a_ponta.py            # tudo, inclusive parar o Inventário
    python3 scripts/teste_ponta_a_ponta.py --sem-docker   # só as chamadas HTTP

Usa só a biblioteca padrão do Python (não precisa instalar nada).
Roda no GitHub Actions a cada envio e também serve de roteiro para o vídeo.
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

# Windows: o console nem sempre é UTF-8 (símbolos ✔ ✘ ▶)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

GATEWAY = "http://127.0.0.1:8000"
SENHA = "Helpdesk2026"
SERVICOS = ("usuarios", "inventario", "chamados", "notificacoes")


def http(metodo: str, caminho: str, token: str | None = None, corpo: dict | None = None, timeout: float = 10):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(GATEWAY + caminho, data=dados, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, texto = r.status, r.read()
    except urllib.error.HTTPError as erro:
        status, texto = erro.code, erro.read()
    ms = (time.perf_counter() - inicio) * 1000
    try:
        return status, json.loads(texto or b"null"), ms
    except ValueError:
        return status, texto.decode(errors="replace"), ms


def passo(texto: str) -> None:
    print(f"\n▶ {texto}")


def confere(condicao: bool, texto: str) -> None:
    print(f"  {'✔' if condicao else '✘'} {texto}")
    if not condicao:
        sys.exit(1)


def esperar(condicao, segundos: float, intervalo: float = 1.0) -> bool:
    limite = time.time() + segundos
    while time.time() < limite:
        try:
            if condicao():
                return True
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            pass
        time.sleep(intervalo)
    return False


def todos_no_ar() -> bool:
    status, saude, _ = http("GET", "/saude", timeout=3)
    return status == 200 and all(s["status"] == "no ar" for s in saude["servicos"].values())


def login(email: str) -> str:
    status, dados, _ = http("POST", "/auth/login", corpo={"email": email, "senha": SENHA})
    confere(status == 200, f"login de {email}")
    return dados["access_token"]


def docker(*args: str) -> str:
    return subprocess.run(["docker", "compose", *args], check=True, capture_output=True, text=True).stdout


def main() -> None:
    com_docker = "--sem-docker" not in sys.argv

    passo("Esperando todos os serviços ficarem no ar (GET /saude do gateway)")
    confere(esperar(todos_no_ar, 120), "gateway, Usuários, Inventário, Chamados e Notificações no ar")

    passo("Segurança")
    status, _, _ = http("GET", "/chamados")
    confere(status == 401, "chamada sem token recebe 401")
    status, _, _ = http("GET", "/chamados", token="token.inventado.aqui")
    confere(status == 401, "token inventado recebe 401")
    carla, ana, bruno = login("carla@empresa.com"), login("ana@empresa.com"), login("bruno@empresa.com")

    passo("Fluxo completo de um chamado (como técnica)")
    status, c, _ = http("POST", "/chamados", carla, {"titulo": "Teste ponta a ponta", "descricao": "Monitor piscando",
                                                     "prioridade": "alta", "ativo_id": 1})
    confere(status == 201 and c["status"] == "aberto", f"abriu o chamado #{c.get('id')} com o equipamento 1")
    cid = c["id"]
    status, c, _ = http("PATCH", f"/chamados/{cid}/atribuir", carla, {"tecnico_id": 4})
    confere(status == 200 and c["status"] == "em_atendimento", "atribuiu à Carla (conferida no serviço de Usuários)")
    status, c, _ = http("PATCH", f"/chamados/{cid}/status", carla, {"status": "resolvido"})
    confere(status == 200 and c["status"] == "resolvido", "resolveu")
    status, _, _ = http("POST", f"/chamados/{cid}/comentarios", carla, {"texto": "Cabo trocado."})
    confere(status == 201, "comentou")
    status, c, _ = http("PATCH", f"/chamados/{cid}/status", carla, {"status": "fechado"})
    confere(status == 200 and c["status"] == "fechado", "fechou")
    status, painel, _ = http("GET", "/chamados/painel", carla)
    confere(status == 200 and painel["total"] >= 1, f"painel: {painel}")

    passo("Permissões")
    status, c, _ = http("POST", "/chamados", bruno, {"titulo": "Chamado do Bruno", "descricao": "Teclado", "prioridade": "baixa"})
    status, _, _ = http("GET", f"/chamados/{c['id']}", ana)
    confere(status == 404, "Ana não vê o chamado do Bruno (404)")
    status, _, _ = http("PATCH", f"/chamados/{c['id']}/atribuir", ana, {"tecnico_id": 4})
    confere(status == 403, "Ana (solicitante) não atribui chamados (403)")

    passo("Eventos chegando ao serviço de Notificações (pela fila)")
    def chegou() -> bool:
        _, avisos, _ = http("GET", "/notificacoes", carla)
        return any(a["tipo"] == "ChamadoAtribuido" and f"#{cid} " in a["mensagem"] for a in avisos)
    confere(esperar(chegou, 15), f"Carla recebeu o aviso ChamadoAtribuido do chamado #{cid}")

    if not com_docker:
        print("\nTudo certo (sem os passos que usam o docker).")
        return

    passo("Bancos separados: cada serviço só tem o próprio arquivo de banco")
    for servico in SERVICOS:
        arquivos = docker("exec", "-T", servico, "python", "-c", "import os; print(sorted(os.listdir('/dados')))").strip()
        confere(arquivos == f"['{servico}.db']", f"{servico}: /dados = {arquivos}")

    passo("Só o gateway publica porta para fora do Docker")
    saida = docker("ps", "--format", "json").strip()
    conteineres = json.loads(saida) if saida.startswith("[") else [json.loads(linha) for linha in saida.splitlines()]
    expostos = sorted({c["Service"] for c in conteineres for p in (c.get("Publishers") or []) if p.get("PublishedPort")})
    confere(expostos == ["gateway"], f"serviços com porta publicada: {expostos}")

    passo("Falha de um serviço: docker compose stop inventario")
    docker("stop", "inventario")
    try:
        status, _, _ = http("GET", "/usuarios", carla)
        confere(status == 200, "lista de usuários continua funcionando")
        status, _, _ = http("GET", "/chamados", carla)
        confere(status == 200, "lista de chamados continua funcionando")
        status, erro, ms = http("POST", "/chamados", carla, {"titulo": "Com equipamento", "descricao": "Inventário fora",
                                                            "prioridade": "media", "ativo_id": 1})
        confere(status == 503, f"abrir com equipamento: {status} {erro.get('detail') if isinstance(erro, dict) else erro}")
        confere(ms < 5000, f"respondeu em {ms:.0f} ms (sem travar)")
        status, _, _ = http("POST", "/chamados", carla, {"titulo": "Sem equipamento", "descricao": "Inventário fora",
                                                        "prioridade": "baixa"})
        confere(status == 201, "abrir sem equipamento continua funcionando")
    finally:
        passo("docker compose start inventario")
        docker("start", "inventario")
    confere(esperar(todos_no_ar, 60), "Inventário de volta")
    confere(esperar(lambda: http("POST", "/chamados", carla, {"titulo": "De volta", "descricao": "Inventário voltou",
                                                             "prioridade": "baixa", "ativo_id": 1})[0] == 201, 30, 2),
            "abrir com equipamento voltou a funcionar (disjuntor fechou)")

    print("\nTudo certo!")


if __name__ == "__main__":
    main()
