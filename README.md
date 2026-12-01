# HelpDesk TI · versão em microsserviços (Versão 1 · Base)

> **Esta é a Versão 1** de 4 (veja [COMPARACAO.md](COMPARACAO.md)): gateway em FastAPI, SQLite por serviço e fila no Redis Streams.

> 🎥 **Vídeos:**
> - [Como o código funciona (3 min)](docs/videos/como-o-codigo-funciona.mp4): o caminho de uma requisição pelo código, do gateway às notificações
> - [Demonstração com o sistema rodando (2 min)](docs/videos/demonstracao-sistema-rodando.mp4): subir os serviços, fluxo completo de um chamado, segurança, bancos separados e testes
>
> Aluno: José Lucas Luiz da Silva · Arquitetura de Software · Prof. Filipe Cavalcante

Sistema de chamados de TI (no estilo de um GLPI simplificado), feito em **Python + FastAPI**.
O ponto de partida era um **monólito** (uma aplicação, um banco, uma implantação). Aqui ele foi
separado em **cinco serviços independentes**, cada um com o **seu próprio banco**, conversando por
**HTTP** e por **eventos**, atrás de um **API Gateway**. Todas as funcionalidades e regras continuam iguais.

## Arquitetura

```mermaid
flowchart TB
    Tela[Tela do HelpDesk<br/>navegador] -->|"HTTP :8000"| Gateway

    subgraph publica[Rede pública do Docker]
        Gateway[API Gateway<br/>roteia · confere token · X-Request-ID · /saude]
    end

    subgraph interna[Rede interna do Docker · sem portas publicadas e sem internet]
        SU[Serviço de Usuários<br/>login · emite tokens]
        SI[Serviço de Inventário]
        SC[Serviço de Chamados<br/>SLA · status · comentários]
        SN[Serviço de Notificações]
        Fila[[Redis Streams<br/>fila helpdesk:eventos]]
        BU[(banco-usuarios)]
        BI[(banco-inventario)]
        BC[(banco-chamados<br/>+ caixa de saída)]
        BN[(banco-notificacoes)]
    end

    Gateway --> SU
    Gateway --> SI
    Gateway --> SC
    Gateway --> SN

    SC -->|"GET /usuarios/{id}<br/>token repassado · timeout · disjuntor"| SU
    SC -->|"GET /ativos/{id}<br/>token repassado · timeout · disjuntor"| SI

    SU --> BU
    SI --> BI
    SC --> BC
    SN --> BN

    SC -. "ChamadoAberto<br/>ChamadoAtribuido<br/>ChamadoResolvido" .-> Fila
    Fila -. grupo de consumidores .-> SN
    SU -. limite de tentativas de login .-> Fila
```

| Serviço | Pasta | Responsabilidade | Banco | Fala com |
|---|---|---|---|---|
| **API Gateway** | `servicos/gateway` | Ponto único de entrada (porta 8000), serve a tela, encaminha rotas, confere o token na entrada, mostra a saúde de todos | — | todos (HTTP) |
| **Usuários** | `servicos/usuarios` | Contas, perfis, **login** (único que confere senha e **emite** tokens) | `usuarios.db` | Redis (limite de login) |
| **Inventário** | `servicos/inventario` | Equipamentos de TI | `inventario.db` | ninguém |
| **Chamados** | `servicos/chamados` | Abrir, atribuir, status, comentários, painel, SLA | `chamados.db` | Usuários e Inventário (HTTP), fila (eventos) |
| **Notificações** | `servicos/notificacoes` | Consome eventos e grava os avisos | `notificacoes.db` | fila (eventos) |
| **Redis** | imagem oficial | Fila de eventos (Redis Streams) e contador de tentativas de login | volume `fila` | — |

### Como uma ação atravessa o sistema (exemplo: atribuir um chamado)

```mermaid
sequenceDiagram
    autonumber
    participant T as Tela
    participant G as Gateway
    participant C as Chamados
    participant U as Usuários
    participant DB as banco-chamados
    participant F as Fila (Redis)
    participant N as Notificações

    T->>G: PATCH /chamados/1/atribuir (Bearer token)
    G->>G: confere token, cria X-Request-ID
    G->>C: repassa (token + X-Request-ID)
    C->>C: confere token e permissão (técnico/admin)
    C->>U: GET /usuarios/4 (mesmo token, timeout 2 s)
    U-->>C: 200 · perfil = tecnico
    C->>DB: UPDATE chamado + INSERT evento (mesma transação)
    C-->>G: 200 chamado em atendimento
    G-->>T: 200
    C--)F: publicador envia ChamadoAtribuido
    F--)N: entrega ao grupo "notificacoes"
    N->>N: grava aviso para o técnico (ignora repetidos)
```

## Como rodar

Precisa só do **Docker** (com o Compose).

```bash
docker compose up --build
```

Pronto: não é preciso criar `.env` nem ajustar nada. Depois abra:

- **Tela do HelpDesk:** http://localhost:8000 (no topo aparecem os indicadores de cada serviço, verde = no ar)
- **Saúde de todos os serviços:** http://localhost:8000/saude

Comandos úteis:

```bash
docker compose ps                    # todos os contêineres e o estado de saúde
docker compose logs -f chamados      # logs de um serviço (cada linha traz o id de rastreio)
docker compose stop inventario       # derruba só o Inventário (teste de falha)
docker compose start inventario      # sobe de novo
docker volume ls | grep banco        # um volume (banco) por serviço
docker compose down -v               # desliga e apaga os dados (volta aos dados de exemplo)
python3 scripts/teste_ponta_a_ponta.py   # testa tudo pelo gateway, inclusive a falha do Inventário
```

Cada serviço também pode subir **sozinho**, por exemplo `docker compose up --build inventario`.

### Sem Docker (Windows, Linux ou Mac, só com Python 3.11+)

Dê dois cliques em **`INICIAR-SEM-DOCKER.cmd`** (ou rode `python scripts/rodar_local.py`). Na primeira vez ele cria um
ambiente virtual e instala as dependências; depois sobe os 5 serviços em portas separadas (gateway 8000, usuários 8001,
inventário 8002, chamados 8003, notificações 8004), cada um com o seu banco SQLite em `dados-local/`, e abre a tela.
Sem Redis, um repasse local (`scripts/repasse_local.py`) leva os eventos da caixa de saída até as Notificações.

- **`TESTAR.cmd`**: roda os testes de todos os serviços e salva em `resultado-testes.txt`.
- **`TESTE-PONTA-A-PONTA.cmd`**: com o sistema no ar, testa o fluxo completo pelo gateway.

### Contas de acesso

Todas usam a senha **`Helpdesk2026`** (definida em `SENHA_EXEMPLO`).

| E-mail | Perfil | O que pode fazer |
|---|---|---|
| `admin@empresa.com` | Administrador | Tudo, inclusive cadastrar usuários |
| `carla@empresa.com` | Técnica | Ver todos os chamados, atribuir, resolver e cadastrar equipamentos |
| `diego@empresa.com` | Técnico | O mesmo que a Carla |
| `ana@empresa.com` | Solicitante | Abrir chamados e ver só os próprios |
| `bruno@empresa.com` | Solicitante | O mesmo que a Ana |

> Estas contas têm senha conhecida e servem só para aula. Em produção, use `DADOS_EXEMPLO=0`.

### Configuração (opcional)

Copie `.env.example` para `.env` se quiser mudar algo. O `.env` é lido por todos os serviços e nunca vai para o GitHub.

| Variável | Para que serve | Padrão |
|---|---|---|
| `JWT_SEGREDO` | Segredo que assina e confere os tokens (mín. 32 caracteres) | gerado na 1ª subida |
| `TOKEN_MINUTOS` | Validade do login | 60 |
| `TIMEOUT_SEGUNDOS` | Quanto o Chamados espera por Usuários/Inventário | 2 |
| `DADOS_EXEMPLO` / `SENHA_EXEMPLO` | Dados e senha de exemplo | 1 / Helpdesk2026 |
| `DOCS` | Swagger de cada serviço (só dentro da rede interna) | 1 |

## Testes

Cada serviço tem os **próprios testes** e roda sozinho:

```bash
cd servicos/chamados          # ou usuarios, inventario, notificacoes, gateway
pip install -r requirements-dev.txt
pytest -q
```

| Serviço | O que os testes cobrem |
|---|---|
| Usuários | login, bloqueio após 5 senhas erradas, token falso/vencido/`alg: none`, usuário desativado, hash scrypt, senha fraca, permissões |
| Inventário | cadastro, filtro, 404, patrimônio repetido, token de outro segredo, perfil inventado no token, permissões |
| Chamados | SLA, transições, atribuição, comentários, painel, **token repassado**, **503 com Inventário/Usuários fora**, **timeout**, **disjuntor**, **eventos na caixa de saída**, fila fora do ar, permissões |
| Notificações | cada evento vira o aviso certo, evento repetido ignorado, fila de falhas, cada um vê só os seus |
| Gateway | roteamento, filtros de cabeçalhos, 401 na entrada, 503/504, `/saude`, limite de tamanho, tela e CSP |

No **GitHub Actions** (`.github/workflows/testes.yml`), a cada envio:

1. os testes dos 5 serviços rodam **em paralelo**, cada um no seu ambiente, junto com o `pip-audit`;
2. depois, o sistema inteiro sobe com `docker compose up --build` e o
   [`scripts/teste_ponta_a_ponta.py`](scripts/teste_ponta_a_ponta.py) testa pelo gateway:
   fluxo completo, 401 sem token, permissões, eventos chegando, um banco por serviço,
   só o gateway exposto e a **queda do Inventário**.

## Decisões de arquitetura

| # | Decisão | Por quê | Custo / o que fica mais difícil |
|---|---|---|---|
| 1 | **Gateway em FastAPI + httpx** (não Nginx) | Além de rotear, confere o token na entrada, cria o id de rastreio, filtra cabeçalhos e monta o `/saude` de todos | Mais um serviço Python para manter |
| 2 | **Token conferido em todos os serviços, sem perguntar a ninguém** (JWT assinado) | Chamados e Inventário continuam funcionando mesmo com Usuários fora | Um usuário desativado só perde o acesso quando o token vence (máx. `TOKEN_MINUTOS`). O serviço de Usuários, que é o dono, confere no banco a cada requisição |
| 3 | **Token do usuário repassado** nas chamadas entre serviços | Cada serviço aplica as próprias permissões sobre quem realmente pediu; não existe "superusuário interno" | O serviço chamado precisa aceitar o mesmo token |
| 4 | **Timeout + nova tentativa + disjuntor (circuit breaker)** no Chamados | Serviço lento não trava o Chamados (falha em cascata). Após 3 falhas seguidas, o disjuntor abre por 15 s e responde 503 na hora | Mais estados para entender e testar |
| 5 | **503 com mensagem e `Retry-After`** em vez de erro genérico | A tela mostra "O serviço de Inventário está indisponível…", e o resto continua carregando | — |
| 6 | **Sem chaves estrangeiras entre serviços**; ids viram números simples | Cada banco é independente. A validação passa a ser a chamada HTTP antes de gravar | Consistência eventual: se um equipamento for apagado no Inventário, o chamado antigo continua com o id |
| 7 | **SQLite, um volume por serviço** | Simples, sem servidor de banco, e mostra bem a separação (`/dados/<servico>.db`) | Em produção, trocar por um PostgreSQL por serviço (só muda `DATABASE_URL`) |
| 8 | **Redis Streams** como fila, com **grupo de consumidores** | Já é usado para o limite de login; o grupo guarda até onde leu, então eventos não se perdem se Notificações cair | Mais um componente de infraestrutura |
| 9 | **Caixa de saída (Transactional Outbox)** | O evento é gravado na mesma transação do chamado: nunca há chamado sem evento. Se a **fila** cair, os eventos esperam no banco e são reenviados | Entrega "pelo menos uma vez": pode repetir → resolvido com o item 10 |
| 10 | **Consumidor idempotente** (`evento_id` único) e **fila de falhas** | Evento repetido não gera aviso duplicado; evento com defeito não trava a fila | — |
| 11 | **Eventos contam fatos, não mensagens** | O Chamados não sabe quem será avisado nem o texto; quem decide é o Notificações. Novo aviso = mudar um serviço só | — |
| 12 | **Biblioteca `comum/` copiada no build** de cada imagem | Conferência de token e cabeçalhos de segurança idênticos em todos, sem duplicar código | Mudar a biblioteca exige rebuild dos serviços (cada imagem continua independente) |
| 13 | **Segredo gerado por um contêiner de inicialização** (`segredos`) | `docker compose up` funciona sem ajuste manual e o segredo nunca está no código nem é igual entre instalações | Se o volume `segredos` for apagado, todos os logins expiram |
| 14 | **Rede `interna` com `internal: true`** | Serviços, bancos e Redis não têm porta publicada nem saída para a internet; só o gateway está também na rede `publica` | — |
| 15 | **Limite de login no Redis** (com reserva em memória) | Com várias réplicas do Usuários, o bloqueio continua valendo para todas | Se o Redis cair, o limite volta a ser por réplica |
| 16 | **Id de rastreio `X-Request-ID`** | Uma ação na tela aparece com o mesmo id nos logs do gateway, Chamados e Usuários | — |

## O que mudou em relação ao monólito

| | Monólito | Microsserviços |
|---|---|---|
| Implantação | Tudo junto | Cada serviço é publicado e reiniciado sozinho |
| Banco | Um só, com chaves estrangeiras entre módulos | Um por serviço; ligação por id e validação por HTTP |
| Chamada entre partes | Função (sempre funciona, nanossegundos) | Rede (pode falhar ou demorar): timeout, disjuntor, 503 |
| Notificações | Gravadas na mesma transação | Evento na fila; avisos chegam alguns milissegundos depois |
| Falha | Se algo cai, cai tudo | Se o Inventário cai, só abrir chamado *com equipamento* para de funcionar |
| Segurança | Uma porta, um processo | Token conferido em cada serviço, só o gateway exposto, rede interna isolada |
| Depuração | Um log | Vários logs → id de rastreio para juntar |
| Testes | Um conjunto | Um conjunto por serviço + teste de ponta a ponta |

**Ficou melhor:** cada time publica o seu serviço sem esperar os outros; uma falha fica isolada;
cada parte pode escalar sozinha (por exemplo, mais réplicas do Chamados).
**Ficou mais difícil:** existe a rede no meio (latência e falhas), os dados ficam espalhados
(sem *join* entre bancos, consistência eventual) e há mais coisas para subir, monitorar e depurar.

## Estrutura

```
comum/helpdesk_comum/      # biblioteca comum: tokens, segurança HTTP, rastreio, erros, fábrica de app
servicos/
├── gateway/               # app/main.py (roteamento e /saude) + web/ (a tela)
├── usuarios/              # login, senhas (scrypt), limite de tentativas, usuários
├── inventario/            # equipamentos
├── chamados/              # regras de chamados, clientes.py (HTTP + disjuntor), eventos.py (outbox)
└── notificacoes/          # consumidor.py (fila), avisos.py (evento → mensagem)
    └── cada um: app/, tests/, Dockerfile, requirements.txt, pytest.ini
scripts/teste_ponta_a_ponta.py
docker-compose.yml
```

## Rotas principais (todas pelo gateway, porta 8000)

Todas exigem login, exceto `POST /auth/login`, `GET /saude` e a tela.

| Método | Rota | Serviço | Quem pode |
|---|---|---|---|
| POST | `/auth/login` | Usuários | Todos |
| GET | `/auth/eu` | Usuários | Logado |
| POST / GET | `/usuarios`, `/usuarios/{id}` | Usuários | Admin / logado |
| POST / GET | `/ativos`, `/ativos/{id}` | Inventário | Técnico e admin / logado |
| POST / GET | `/chamados` | Chamados | Logado (solicitante vê só os seus) |
| GET | `/chamados/painel` | Chamados | Logado |
| PATCH | `/chamados/{id}/atribuir` | Chamados → Usuários | Técnico e admin |
| PATCH | `/chamados/{id}/status` | Chamados | Técnico e admin (solicitante: fechar ou reabrir) |
| POST | `/chamados/{id}/comentarios` | Chamados | Envolvidos |
| GET | `/notificacoes` | Notificações | Logado (só as próprias) |
| GET | `/saude` | Gateway (consulta todos) | Todos |

## Segurança

Veja [SECURITY.md](SECURITY.md). O desafio original está em [DESAFIO.md](DESAFIO.md) e o roteiro do vídeo em [docs/roteiro-video.md](docs/roteiro-video.md).
