def solicitar(resultado, pedido_id):
    return {'provedor': 'MOCK', 'referencia': 'mock-' + str(pedido_id),
            'status': 'APROVADO' if resultado == 'APROVADO' else 'RECUSADO',
            'mensagem': 'Pagamento simulado, sem cobranca real'}
