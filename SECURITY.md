# Segurança

Este projeto é didático, mas segue práticas de segurança reais. Esta página
explica o que já está protegido e o que fica como responsabilidade de quem
for colocar o sistema em produção. A versão em microsserviços mantém tudo o
que o monólito protegia e acrescenta as proteções da seção
[Específico de microsserviços](#específico-de-microsserviços).

## O que está protegido

| Risco | Proteção |
|---|---|
| Acesso sem login | Todas as rotas, exceto `/auth/login`, `/saude` e a tela, exigem token JWT (`Authorization: Bearer ...`). |
| Senhas vazadas do banco | Senhas guardadas só como hash **scrypt** com sal aleatório. A senha nunca é salva nem devolvida pela API. |
| Adivinhar senhas | Bloqueio temporário após 5 tentativas erradas (por e-mail e endereço). Mensagem igual para e-mail inexistente e senha errada. |
| Token falsificado | Token assinado (HS256) com segredo do servidor, com validade, emissor e algoritmo fixos (tokens `alg: none` são recusados). |
| Ver ou mexer no que não é seu | Permissões por perfil: o solicitante só vê os próprios chamados e notificações; só técnicos e administradores atribuem e resolvem; só administradores criam usuários. |
| Agir em nome de outra pessoa | O solicitante e o autor do comentário vêm do token, não do corpo da requisição. Campos extras são recusados. |
| Descobrir o que existe | Chamado de outra pessoa responde "não encontrado" (404), sem revelar que existe. A lista de usuários não mostra e-mails. |
| XSS na tela | Todo texto vindo da API é escapado antes de entrar no HTML; não há scripts embutidos na página; política CSP só permite scripts do próprio servidor. |
| Clickjacking e outros | Cabeçalhos `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`. |
| Dados enormes | Limites de tamanho em todos os campos e corpo da requisição limitado a 64 KB. |
| SQL injection | Acesso ao banco só pelo SQLAlchemy, com parâmetros (sem SQL montado com texto). |
| Erros que vazam detalhes | Erros de banco respondem com mensagem genérica. |
| Dependências vulneráveis | Versões fixas, `pip-audit` no GitHub Actions a cada envio e Dependabot semanal. |
| Contêiner | Todos rodam como usuário sem privilégios, sistema de arquivos somente leitura, sem capacidades extras. |
| Segredos no código | Segredos só pelo `.env` (fora do Git) ou gerados na primeira subida pelo contêiner `segredos`. Sem segredo, o serviço se recusa a subir. |

## Específico de microsserviços

| Risco | Proteção |
|---|---|
| Serviço interno acessado direto | Só o gateway publica porta (`127.0.0.1:8000`). Serviços, bancos e Redis ficam na rede `interna` (`internal: true`), sem portas e sem saída para a internet. |
| Confiar só no gateway | **Todo serviço confere o token** antes de responder (biblioteca `comum/`), e o gateway confere de novo na entrada (defesa em profundidade). |
| Serviço agindo como "superusuário" | Nas chamadas entre serviços, o **token do usuário é repassado**: Usuários e Inventário aplicam as permissões de quem realmente pediu. |
| Segredo diferente em cada serviço | Todos leem o mesmo `JWT_SEGREDO` (do `.env` ou do arquivo gerado, montado só para leitura, dono `10001`, permissão `0400`). |
| Banco de outro serviço | Um volume por serviço; nenhum serviço monta o volume de outro. |
| Cabeçalhos forjados | O gateway só repassa `Authorization`, `Content-Type`, `Accept` e `Accept-Language`, e define ele mesmo `X-Forwarded-For` (o cliente não consegue forjar o próprio IP para fugir do limite de login). Na volta, só passam cabeçalhos conhecidos. |
| Falha em cascata | Timeout em todas as chamadas, disjuntor e 503 claro: um serviço lento não derruba os outros. |
| Força bruta distribuída entre réplicas | O limite de tentativas de login fica no Redis (chaves com hash, sem e-mail em texto). |
| Rastreio injetado nos logs | O `X-Request-ID` recebido só é aceito se tiver letras, números e hífen (até 64); senão é trocado. |

## Antes de usar em produção

- Defina `JWT_SEGREDO` com pelo menos 32 caracteres aleatórios.
- Rode com `DADOS_EXEMPLO=0` (os usuários de exemplo têm senha conhecida) e `DOCS=0`.
- Coloque o sistema atrás de HTTPS (por exemplo, um proxy reverso com certificado).
- Troque o SQLite por um banco gerenciado (PostgreSQL) por serviço, com backup.
- Proteja o Redis com senha/ACL e TLS, e use TLS (ou mTLS) também entre os serviços.
- Considere tokens de vida curta com renovação, ou uma lista de tokens revogados, já que os serviços conferem o token sem consultar o banco de usuários.

## Como relatar um problema

Encontrou uma falha? Não abra uma issue pública: envie os detalhes diretamente ao professor.
