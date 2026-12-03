from datetime import datetime, timezone

CANAIS = ['APP', 'TOTEM', 'BALCAO', 'PICKUP', 'WEB']
PERFIS = ['CLIENTE', 'ATENDENTE', 'COZINHA', 'GERENTE', 'ADMIN']
TRANSICOES = {'PAGO': 'EM_PREPARO', 'EM_PREPARO': 'PRONTO', 'PRONTO': 'ENTREGUE'}

class Erro(Exception):
    def __init__(self, status, mensagem):
        self.status = status
        self.mensagem = mensagem

def exigir(condicao, mensagem, status=422):
    if not condicao:
        raise Erro(status, mensagem)

def agora():
    return datetime.now(timezone.utc).isoformat()

def inteiro(valor, nome, minimo=1):
    exigir(type(valor) is int and valor >= minimo, nome + ' invalido')
    return valor
