"""Biblioteca comum dos microsserviços do HelpDesk TI.

Fica aqui só o que é *infraestrutura* e precisa ser igual em todos os serviços:
conferir o token JWT, os cabeçalhos de segurança, o id de rastreio das
requisições e o formato dos erros. Nenhuma regra de negócio mora aqui:
cada serviço continua dono das próprias regras e do próprio banco.

Cada imagem Docker recebe uma cópia desta pasta no momento do build,
então os serviços continuam sendo publicados de forma independente.
"""
