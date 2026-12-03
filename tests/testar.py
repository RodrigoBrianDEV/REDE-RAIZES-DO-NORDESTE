import json
import os
import sys
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from infrastructure.banco import iniciar, conectar
from api.servidor import servidor

def rodar():
    os.chdir(ROOT)
    evidencias=[]
    colecao=[]
    tokens={}
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['DB_PATH']=str(Path(tmp)/'teste.db')
        iniciar()
        api=servidor('127.0.0.1',0)
        thread=threading.Thread(target=api.serve_forever,daemon=True); thread.start()
        base='http://127.0.0.1:'+str(api.server_port)
        def testar(nome,metodo,rota,esperado,body=None,usuario='cliente',chave=None,verificar=None):
            headers={'Content-Type':'application/json'}
            if usuario in tokens: headers['Authorization']='Bearer '+tokens[usuario]
            if chave: headers['Idempotency-Key']=chave
            req=urllib.request.Request(base+rota,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=metodo)
            try:
                with urllib.request.urlopen(req) as r: status=r.status; resposta=json.load(r)
            except urllib.error.HTTPError as e: status=e.code; resposta=json.load(e)
            ok=status==esperado
            if verificar: ok=ok and verificar(resposta)
            exibida=dict(resposta) if isinstance(resposta,dict) else resposta
            if 'accessToken' in exibida: exibida['accessToken']='[omitido]'
            evidencias.append({'nome':nome,'metodo':metodo,'rota':rota,'precondicao':'Banco novo com seed; executar as etapas anteriores da colecao. Token: '+usuario,'chaveIdempotencia':chave,'entrada':body,'esperado':esperado,'recebido':status,'resposta':exibida,'passou':ok})
            events=[{'listen':'test','script':{'type':'text/javascript','exec':[f'pm.test("Status {esperado}", function () {{ pm.response.to.have.status({esperado}); }});']}}]
            checks={
                'T07':{'total':2400,'status':'AGUARDANDO_PAGAMENTO'},'T08':{'id':1},'T09':{'total':1},
                'T10':{'status':'APROVADO'},'T11':{'status':'PAGO'},'T12':{'status':'EM_PREPARO'},
                'T13':{'status':'PRONTO'},'T14':{'status':'ENTREGUE'},'T16':{'status':'RECUSADO'},
                'T17':{'dados.0.quantidade':48},'T24':{'pontos':24},'T26':{'total':2300},
                'T27':{'status':'CANCELADO'},'T28':{'pontos':24},'T36':{'consentimento':False},
                'T42':{'perfil':'CLIENTE'},'T43':{'id':3},'T45':{'nome':'Unidade Praia'},
                'T46':{'id':3,'preco':500},'T47':{'preco':700},'T48':{'quantidade':8},
                'T49':{'dados.0.quantidade':8},'T50':{'total':1400,'canalPedido':'APP'},
                'T51':{'dados.0.quantidade':6},'T54':{'ativo':0},'T57':{'ativo':1},
                'T58':{'status':'CANCELADO'},'T59':{'dados.0.quantidade':8},'T60':{'total':2},
                'T66':{'page':2,'limit':1,'total':3}
            }.get(nome.split()[0],{})
            for campo,valor in checks.items():
                atual=resposta
                for parte in campo.split('.'): atual=atual[int(parte)] if isinstance(atual,list) else atual[parte]
                ok=ok and atual==valor
                events[0]['script']['exec'].append('pm.test('+json.dumps('Campo '+campo)+', function () { let v=pm.response.json(); '+''.join('v=v['+json.dumps(int(parte) if parte.isdigit() else parte)+'];' for parte in campo.split('.'))+' pm.expect(v).to.eql('+json.dumps(valor)+'); });')
            if esperado>=400:
                ok=ok and resposta.get('error')=='ERRO_'+str(esperado) and isinstance(resposta.get('details'),list) and 'timestamp' in resposta
                events[0]['script']['exec'].append('pm.test("Erro padrao", function () { let r=pm.response.json(); pm.expect(r.error).to.eql("ERRO_'+str(esperado)+'"); pm.expect(r.details).to.be.an("array"); pm.expect(r).to.have.property("timestamp"); pm.expect(r).to.have.property("path"); });')
            if nome.startswith('T23 '):
                events[0]['script']['exec'].append('pm.test("Criacao auditada", function () { pm.expect(pm.response.json().dados.some(x=>x.acao==="PEDIDO_CRIADO")).to.eql(true); });')
            if nome.startswith('T42 '):
                events[0]['script']['exec'].append('pm.test("Senha nao exposta", function () { pm.expect(pm.response.json()).not.to.have.property("senha"); });')
            evidencias[-1]['passou']=ok
            if rota in ['/auth/login','/auth/refresh'] and esperado==200:
                tokens[usuario]=resposta.get('accessToken','')
                events[0]['script']['exec'].append('pm.collectionVariables.set("token_'+usuario+'", pm.response.json().accessToken);')
            if rota=='/auth/refresh':
                events.append({'listen':'prerequest','script':{'type':'text/javascript','exec':['pm.collectionVariables.set("token_antigo",pm.collectionVariables.get("token_cliente"));']}})
            if nome.startswith('T50 '): events[0]['script']['exec'].append('pm.collectionVariables.set("pedido_novo",pm.response.json().id);')
            if nome.startswith('T07 '): events[0]['script']['exec'].append('pm.collectionVariables.set("pedido",pm.response.json().id);')
            if nome.startswith('T15 '): events[0]['script']['exec'].append('pm.collectionVariables.set("pedido_recusado",pm.response.json().id);')
            if nome.startswith('T26 '): events[0]['script']['exec'].append('pm.collectionVariables.set("pedido_cancelar",pm.response.json().id);')
            url=rota
            if '/pedidos/1' in url: url=url.replace('/pedidos/1','/pedidos/{{pedido}}')
            elif '/pedidos/2' in url: url=url.replace('/pedidos/2','/pedidos/{{pedido_recusado}}')
            elif '/pedidos/3' in url: url=url.replace('/pedidos/3','/pedidos/{{pedido_cancelar}}')
            elif '/pedidos/4' in url: url=url.replace('/pedidos/4','/pedidos/{{pedido_novo}}')
            ph=[{'key':'Content-Type','value':'application/json'}]
            if usuario!='nenhum' and rota!='/auth/login': ph.append({'key':'Authorization','value':'Bearer {{token_'+usuario+'}}'})
            if chave: ph.append({'key':'Idempotency-Key','value':chave+'-{{execucao}}'})
            request={'method':metodo,'header':ph,'url':'{{baseUrl}}'+url}
            if body is not None: request['body']={'mode':'raw','raw':json.dumps(body,ensure_ascii=False),'options':{'raw':{'language':'json'}}}
            colecao.append({'name':nome,'request':request,'event':events})
            print(('OK ' if ok else 'FALHOU ')+nome+' -> '+str(status))
            if not ok: raise AssertionError(evidencias[-1])
            return resposta
        testar('T01 Login cliente','POST','/auth/login',200,{'email':'cliente@teste.local','senha':'Teste@123'})
        testar('T02 Login gerente','POST','/auth/login',200,{'email':'gerente@teste.local','senha':'Teste@123'},'gerente')
        testar('T03 Sem token','GET','/pedidos',401,usuario='nenhum')
        testar('T04 Cliente sem permissao','POST','/produtos',403,{'nome':'Bolo','preco':500})
        testar('T05 Listar unidades','GET','/unidades',200)
        testar('T06 Consultar cardapio','GET','/produtos?unidadeId=1',200)
        pedido={'unidadeId':1,'canalPedido':'TOTEM','itens':[{'produtoId':1,'quantidade':2}]}
        testar('T07 Criar pedido','POST','/pedidos',201,pedido,chave='pedido-1',verificar=lambda r:r['total']==2400 and r['status']=='AGUARDANDO_PAGAMENTO')
        testar('T08 Repetir pedido idempotente','POST','/pedidos',200,pedido,chave='pedido-1',verificar=lambda r:r['id']==1)
        testar('T09 Filtrar canal','GET','/pedidos?canalPedido=TOTEM',200,verificar=lambda r:r['total']==1)
        testar('T10 Pagar aprovado','POST','/pedidos/1/pagamentos',201,{'resultado':'APROVADO'})
        testar('T11 Consultar pago','GET','/pedidos/1',200,verificar=lambda r:r['status']=='PAGO')
        testar('T12 Iniciar preparo','PATCH','/pedidos/1/status',200,{'status':'EM_PREPARO'},'gerente')
        testar('T13 Pedido pronto','PATCH','/pedidos/1/status',200,{'status':'PRONTO'},'gerente')
        testar('T14 Entregar pedido','PATCH','/pedidos/1/status',200,{'status':'ENTREGUE'},'gerente')
        testar('T15 Criar pedido para recusa','POST','/pedidos',201,pedido,chave='pedido-2')
        testar('T16 Pagamento recusado','POST','/pedidos/2/pagamentos',201,{'resultado':'RECUSADO'},verificar=lambda r:r['status']=='RECUSADO')
        testar('T17 Conferir estoque estornado','GET','/estoque?unidadeId=1',200,usuario='gerente',verificar=lambda r:r['dados'][0]['quantidade']==48)
        testar('T18 Sem canal','POST','/pedidos',422,{'unidadeId':1,'itens':[{'produtoId':1,'quantidade':1}]},chave='sem-canal')
        testar('T19 Quantidade negativa','POST','/pedidos',422,dict(pedido,itens=[{'produtoId':1,'quantidade':-1}]),chave='negativo')
        testar('T20 Produto inexistente','POST','/pedidos',404,dict(pedido,itens=[{'produtoId':999,'quantidade':1}]),chave='inexistente')
        testar('T21 Sem estoque','POST','/pedidos',409,dict(pedido,itens=[{'produtoId':1,'quantidade':999}]),chave='sem-estoque')
        testar('T22 Transicao invalida','PATCH','/pedidos/1/status',409,{'status':'PRONTO'},'gerente')
        testar('T23 Auditoria','GET','/auditoria?limit=100',200,usuario='gerente',verificar=lambda r:any(x['acao']=='PEDIDO_CRIADO' for x in r['dados']))
        testar('T24 Saldo fidelidade','GET','/fidelidade',200,verificar=lambda r:r['pontos']==24)
        testar('T25 Entrada estoque','POST','/estoque/movimentos',201,{'unidadeId':1,'produtoId':1,'quantidade':5},'gerente')
        testar('T26 Criar pedido com resgate','POST','/pedidos',201,dict(pedido,pontos=10),chave='resgate',verificar=lambda r:r['total']==2300)
        testar('T27 Cancelar pedido','PATCH','/pedidos/3/status',200,{'status':'CANCELADO'})
        testar('T28 Pontos devolvidos','GET','/fidelidade',200,verificar=lambda r:r['pontos']==24)
        testar('T29 Login errado','POST','/auth/login',401,{'email':'cliente@teste.local','senha':'errada'},'nenhum')
        testar('T30 Canal invalido','POST','/pedidos',422,dict(pedido,canalPedido='OUTRO'),chave='canal-ruim')
        testar('T31 Unidade inexistente','POST','/pedidos',404,dict(pedido,unidadeId=999),chave='unidade-ruim')
        testar('T32 Email invalido','POST','/usuarios',422,{'nome':'Teste','email':'ruim','senha':'Teste@123'},'nenhum')
        testar('T33 Outro cliente','POST','/usuarios',201,{'nome':'Outro teste','email':'outro@teste.local','senha':'Teste@123'},'nenhum')
        testar('T34 Login outro cliente','POST','/auth/login',200,{'email':'outro@teste.local','senha':'Teste@123'},'outro')
        testar('T35 Pedido de outro cliente','GET','/pedidos/1',403,usuario='outro')
        testar('T36 Revogar consentimento','PATCH','/fidelidade/consentimento',200,{'consentimento':False})
        testar('T37 Logout','POST','/auth/logout',200,{})
        testar('T38 Token revogado','GET','/pedidos',401)
        testar('T39 Entrar novamente','POST','/auth/login',200,{'email':'cliente@teste.local','senha':'Teste@123'})
        tokens['antigo']=tokens['cliente']
        testar('T40 Renovar token','POST','/auth/refresh',200,{})
        testar('T41 Token anterior invalido','GET','/usuarios/me',401,usuario='antigo')
        testar('T42 Perfil sem hash de senha','GET','/usuarios/me',200,verificar=lambda r:'senha' not in r and 'email' in r)
        testar('T43 Cadastrar unidade','POST','/unidades',201,{'nome':'Unidade Nova'},'gerente')
        testar('T44 Consultar unidade','GET','/unidades/3',200)
        testar('T45 Alterar unidade','PATCH','/unidades/3',200,{'nome':'Unidade Praia'},'gerente')
        testar('T46 Cadastrar produto','POST','/produtos',201,{'nome':'Bolo','preco':500},'gerente')
        testar('T47 Alterar preco','PATCH','/produtos/3',200,{'preco':700},'gerente')
        testar('T48 Abastecer nova unidade','POST','/estoque/movimentos',201,{'unidadeId':3,'produtoId':3,'quantidade':8},'gerente')
        testar('T49 Cardapio nova unidade','GET','/produtos?unidadeId=3',200)
        novo={'unidadeId':3,'canalPedido':'APP','itens':[{'produtoId':3,'quantidade':2}]}
        testar('T50 Pedido na nova unidade','POST','/pedidos',201,novo,chave='novo')
        testar('T51 Reserva na unidade correta','GET','/estoque?unidadeId=3',200,usuario='gerente')
        testar('T52 Chave com corpo diferente','POST','/pedidos',409,dict(novo,canalPedido='WEB'),chave='novo')
        testar('T53 Repetir pagamento aprovado','POST','/pedidos/1/pagamentos',200,{'resultado':'APROVADO'})
        testar('T54 Excluir produto sem perder historico','DELETE','/produtos/3',200,usuario='gerente')
        testar('T55 Produto inativo invisivel','GET','/produtos/3',404)
        testar('T56 Venda de produto inativo','POST','/pedidos',409,novo,chave='inativo')
        testar('T57 Reativar produto','PATCH','/produtos/3',200,{'ativo':True},'gerente')
        testar('T58 Cancelar reserva nova','PATCH','/pedidos/4/status',200,{'status':'CANCELADO'})
        testar('T59 Estornar unidade correta','GET','/estoque?unidadeId=3',200,usuario='gerente')
        testar('T60 Historico fidelidade','GET','/fidelidade/historico',200)
        testar('T61 Saida maior que estoque','POST','/estoque/movimentos',409,{'unidadeId':3,'produtoId':3,'quantidade':-99},'gerente')
        testar('T62 Cliente nao altera produto','PATCH','/produtos/3',403,{'preco':1})
        testar('T63 Cliente nao cria unidade','POST','/unidades',403,{'nome':'Outra'})
        testar('T64 Preco invalido','PATCH','/produtos/3',422,{'preco':-1},'gerente')
        testar('T65 Filtro de status invalido','GET','/pedidos?status=INVENTADO',422)
        testar('T66 Paginacao','GET','/unidades?page=2&limit=1',200)
        testar('T67 Paginacao invalida','GET','/unidades?limit=101',422)
        testar('T68 Trocar pagamento ja processado','POST','/pedidos/1/pagamentos',409,{'resultado':'RECUSADO'})
        testar('T69 Cadastro duplicado','POST','/usuarios',409,{'nome':'Teste','email':'cliente@teste.local','senha':'Teste@123'},'nenhum')
        testar('T70 Logout token renovado','POST','/auth/logout',200,{})
        with urllib.request.urlopen(base+'/openapi.json') as r:
            contrato=json.load(r)
            assert contrato['openapi']=='3.0.3'
            assert '/pedidos' in contrato['paths']
        with urllib.request.urlopen(base+'/docs') as r:
            assert r.status==200 and b'SwaggerUIBundle' in r.read()
        with conectar() as db:
            assert db.execute('SELECT COUNT(*) FROM pedidos').fetchone()[0]==4
            assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
        api.shutdown(); api.server_close(); thread.join()
    (ROOT/'docs/evidencias-testes.json').write_text(json.dumps(evidencias,ensure_ascii=False,indent=2),encoding='utf-8')
    pastas=[]
    for nome,intervalo in [('Auth e acesso',(0,4)),('Fluxo principal',(4,17)),('Erros e regras',(17,23)),('Fidelidade estoque e seguranca',(23,38)),('Gestao e validacoes adicionais',(38,len(colecao)))]:
        pastas.append({'name':nome,'item':colecao[intervalo[0]:intervalo[1]]})
    postman={'info':{'name':'Raizes do Nordeste - Rodrigo - RU 5053607','schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json','description':'Rodar em ordem, em banco de demonstracao novo. Todos os valores monetarios em centavos.'},'variable':[{'key':'baseUrl','value':'http://127.0.0.1:8000'}],'event':[{'listen':'prerequest','script':{'type':'text/javascript','exec':['if (!pm.collectionVariables.get("execucao")) pm.collectionVariables.set("execucao", Date.now().toString());']}}],'item':pastas}
    (ROOT/'docs/postman_collection.json').write_text(json.dumps(postman,ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(len(evidencias))+' testes HTTP passaram. Banco temporario, sem alterar dados.db.')

if __name__=='__main__': rodar()
