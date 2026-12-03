import hashlib
import hmac
import json
import secrets
import time
import re
from domain.regras import Erro, exigir, inteiro, agora, CANAIS, TRANSICOES
from infrastructure.banco import conectar, senha_hash
from infrastructure.pagamento import solicitar

def registro(db, usuario, acao, recurso):
    db.execute('INSERT INTO auditoria(usuario_id,acao,recurso,criado_em) VALUES(?,?,?,?)', (usuario,acao,str(recurso),agora()))

def buscar(db, tabela, id):
    r = db.execute('SELECT * FROM ' + tabela + ' WHERE id=?', (id,)).fetchone()
    exigir(r is not None, 'Registro nao encontrado', 404)
    return dict(r)

def perfil(u, permitidos):
    exigir(u['perfil'] in permitidos, 'Sem permissao', 403)

def dono(u, pedido):
    exigir(u['perfil'] != 'CLIENTE' or pedido['cliente_id'] == u['id'], 'Sem permissao',403)

def paginar(query, dados):
    try:
        page, limit = int(query.get('page','1')), int(query.get('limit','10'))
    except (ValueError, TypeError):
        raise Erro(422,'Paginacao invalida')
    exigir(page>0 and 1<=limit<=100, 'Paginacao invalida')
    return {'page':page,'limit':limit,'total':len(dados),'dados':dados[(page-1)*limit:page*limit]}

def executar(metodo, caminho, b, q, token, chave):
    with conectar() as db:
        db.execute('BEGIN IMMEDIATE')
        if caminho == '/usuarios' and metodo == 'POST':
            exigir(isinstance(b.get('nome'),str) and 1<=len(b['nome'])<=100, 'Nome invalido')
            exigir(isinstance(b.get('email'),str) and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',b['email']), 'Email invalido')
            exigir(isinstance(b.get('senha'),str) and 8<=len(b['senha'])<=128,'Senha precisa ter de 8 a 128 caracteres')
            exigir(type(b.get('consentimento',False)) is bool,'Consentimento invalido')
            exigir(not db.execute('SELECT 1 FROM usuarios WHERE email=?',(b['email'].lower(),)).fetchone(),'Email ja cadastrado',409)
            c=db.execute('INSERT INTO usuarios(nome,email,senha,perfil,consentimento,consentido_em) VALUES(?,?,?,\'CLIENTE\',?,?)', (b['nome'],b['email'].lower(),senha_hash(b['senha']),int(b.get('consentimento',False)),agora() if b.get('consentimento') else None))
            registro(db,c.lastrowid,'CADASTRO',c.lastrowid)
            return 201, {'id':c.lastrowid,'perfil':'CLIENTE'}
        if caminho == '/auth/login' and metodo == 'POST':
            exigir(isinstance(b.get('email'),str) and isinstance(b.get('senha'),str),'Informe email e senha')
            u=db.execute('SELECT * FROM usuarios WHERE email=?',(b['email'].lower(),)).fetchone()
            exigir(u is not None and hmac.compare_digest(senha_hash(b['senha'],u['senha'].split(':')[0]),u['senha']), 'Credenciais invalidas',401)
            t=secrets.token_urlsafe(32)
            db.execute('INSERT INTO sessoes VALUES(?,?,?)',(hashlib.sha256(t.encode()).hexdigest(),u['id'],int(time.time())+3600))
            registro(db,u['id'],'LOGIN',u['id'])
            return 200, {'accessToken':t,'tokenType':'Bearer','expiresIn':3600,'perfil':u['perfil']}
        sessao=db.execute('SELECT u.* FROM usuarios u JOIN sessoes s ON s.usuario_id=u.id WHERE s.token=? AND s.expira>?',(hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()
        exigir(sessao is not None,'Token ausente ou invalido',401)
        u=dict(sessao)
        partes=caminho.strip('/').split('/')
        if caminho=='/auth/refresh' and metodo=='POST':
            t=secrets.token_urlsafe(32)
            db.execute('DELETE FROM sessoes WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),))
            db.execute('INSERT INTO sessoes VALUES(?,?,?)',(hashlib.sha256(t.encode()).hexdigest(),u['id'],int(time.time())+3600))
            registro(db,u['id'],'TOKEN_RENOVADO',u['id'])
            return 200,{'accessToken':t,'tokenType':'Bearer','expiresIn':3600,'perfil':u['perfil']}
        if caminho=='/auth/logout' and metodo=='POST':
            db.execute('DELETE FROM sessoes WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),))
            return 200, {'mensagem':'Saiu'}
        if caminho=='/usuarios/me' and metodo=='GET':
            registro(db,u['id'],'CONSULTA_PERFIL',u['id'])
            return 200,{k:u[k] for k in ['id','nome','email','perfil','consentimento','consentido_em']}
        if caminho=='/fidelidade' and metodo=='GET':
            return 200,{'pontos':u['pontos'],'consentimento':bool(u['consentimento'])}
        if caminho=='/fidelidade/historico' and metodo=='GET':
            registro(db,u['id'],'CONSULTA_FIDELIDADE',u['id'])
            dados=[dict(r) for r in db.execute('SELECT id AS pedidoId,status,pontos_usados AS pontosUsados,pontos_ganhos AS pontosGanhos,criado_em AS pedidoCriadoEm FROM pedidos WHERE cliente_id=? AND (pontos_usados>0 OR pontos_ganhos>0) ORDER BY id',(u['id'],))]
            return 200,paginar(q,dados)
        if caminho=='/fidelidade/consentimento' and metodo=='PATCH':
            exigir(type(b.get('consentimento')) is bool,'Consentimento invalido')
            db.execute('UPDATE usuarios SET consentimento=?,consentido_em=? WHERE id=?',(int(b['consentimento']),agora(),u['id']))
            registro(db,u['id'],'CONSENTIMENTO',u['id'])
            return 200,{'consentimento':b['consentimento']}
        if caminho=='/unidades' and metodo=='GET':
            return 200,paginar(q,[dict(r) for r in db.execute('SELECT * FROM unidades ORDER BY id')])
        if caminho=='/unidades' and metodo=='POST':
            perfil(u,['GERENTE','ADMIN'])
            exigir(isinstance(b.get('nome'),str) and 1<=len(b['nome'].strip())<=100,'Nome invalido')
            c=db.execute('INSERT INTO unidades(nome) VALUES(?)',(b['nome'].strip(),))
            registro(db,u['id'],'UNIDADE_CRIADA',c.lastrowid)
            return 201,buscar(db,'unidades',c.lastrowid)
        if len(partes)==2 and partes[0]=='unidades' and partes[1].isdigit():
            unidade=buscar(db,'unidades',int(partes[1]))
            if metodo=='GET':
                return 200,unidade
            if metodo=='PATCH':
                perfil(u,['GERENTE','ADMIN'])
                exigir(isinstance(b.get('nome'),str) and 1<=len(b['nome'].strip())<=100,'Nome invalido')
                db.execute('UPDATE unidades SET nome=? WHERE id=?',(b['nome'].strip(),unidade['id']))
                registro(db,u['id'],'UNIDADE_ALTERADA',unidade['id'])
                return 200,buscar(db,'unidades',unidade['id'])
        if caminho=='/produtos' and metodo=='GET':
            unidade=inteiro(int(q.get('unidadeId','1')),'unidadeId')
            buscar(db,'unidades',unidade)
            dados=[dict(r) for r in db.execute('SELECT p.id,p.nome,p.preco,e.quantidade FROM produtos p JOIN estoque e ON e.produto_id=p.id WHERE e.unidade_id=? AND p.ativo=1 ORDER BY p.id',(unidade,))]
            return 200,paginar(q,dados)
        if caminho=='/produtos' and metodo=='POST':
            perfil(u,['GERENTE','ADMIN'])
            exigir(isinstance(b.get('nome'),str) and 1<=len(b['nome'])<=100,'Nome invalido')
            inteiro(b.get('preco'),'preco')
            c=db.execute('INSERT INTO produtos(nome,preco) VALUES(?,?)',(b['nome'],b['preco']))
            registro(db,u['id'],'PRODUTO_CRIADO',c.lastrowid)
            return 201,buscar(db,'produtos',c.lastrowid)
        if len(partes)==2 and partes[0]=='produtos' and partes[1].isdigit():
            produto=buscar(db,'produtos',int(partes[1]))
            if metodo=='GET':
                exigir(produto['ativo']==1 or u['perfil'] in ['GERENTE','ADMIN'],'Produto inativo',404)
                return 200,produto
            if metodo in ['PATCH','DELETE']:
                perfil(u,['GERENTE','ADMIN'])
                if metodo=='DELETE':
                    db.execute('UPDATE produtos SET ativo=0 WHERE id=?',(produto['id'],))
                    registro(db,u['id'],'PRODUTO_DESATIVADO',produto['id'])
                else:
                    exigir(any(k in b for k in ['nome','preco','ativo']),'Informe nome, preco ou ativo')
                    nome=b.get('nome',produto['nome']); preco=b.get('preco',produto['preco']); ativo=b.get('ativo',bool(produto['ativo']))
                    exigir(isinstance(nome,str) and 1<=len(nome.strip())<=100,'Nome invalido')
                    inteiro(preco,'preco'); exigir(type(ativo) is bool,'Ativo deve ser booleano')
                    db.execute('UPDATE produtos SET nome=?,preco=?,ativo=? WHERE id=?',(nome.strip(),preco,int(ativo),produto['id']))
                    registro(db,u['id'],'PRODUTO_ALTERADO',produto['id'])
                return 200,buscar(db,'produtos',produto['id'])
        if caminho=='/estoque' and metodo=='GET':
            perfil(u,['GERENTE','ADMIN','ATENDENTE'])
            unidade=inteiro(int(q.get('unidadeId','1')),'unidadeId')
            buscar(db,'unidades',unidade)
            return 200,paginar(q,[dict(r) for r in db.execute('SELECT * FROM estoque WHERE unidade_id=? ORDER BY produto_id',(unidade,))])
        if caminho=='/estoque/movimentos' and metodo=='POST':
            perfil(u,['GERENTE','ADMIN'])
            un=inteiro(b.get('unidadeId'),'unidadeId'); pr=inteiro(b.get('produtoId'),'produtoId')
            qt=b.get('quantidade'); exigir(type(qt) is int and qt!=0,'Quantidade invalida')
            buscar(db,'unidades',un); buscar(db,'produtos',pr)
            db.execute('INSERT OR IGNORE INTO estoque VALUES(?,?,0)',(un,pr))
            atual=db.execute('SELECT quantidade FROM estoque WHERE unidade_id=? AND produto_id=?',(un,pr)).fetchone()[0]
            exigir(atual+qt>=0,'Estoque insuficiente',409)
            db.execute('UPDATE estoque SET quantidade=quantidade+? WHERE unidade_id=? AND produto_id=?',(qt,un,pr))
            db.execute('INSERT INTO movimentos(unidade_id,produto_id,quantidade,motivo,criado_em) VALUES(?,?,?,?,?)',(un,pr,qt,'AJUSTE',agora()))
            registro(db,u['id'],'ESTOQUE',pr)
            return 201,{'quantidade':atual+qt}
        if caminho=='/pedidos' and metodo=='GET':
            exigir(q.get('canalPedido') is None or q['canalPedido'] in CANAIS,'Canal invalido')
            exigir(q.get('status') is None or q['status'] in ['AGUARDANDO_PAGAMENTO','PAGO','EM_PREPARO','PRONTO','ENTREGUE','CANCELADO'],'Status invalido')
            dados=[dict(r) for r in db.execute('SELECT * FROM pedidos ORDER BY id')]
            dados=[r for r in dados if (u['perfil']!='CLIENTE' or r['cliente_id']==u['id']) and (not q.get('canalPedido') or r['canalPedido']==q['canalPedido']) and (not q.get('status') or r['status']==q['status'])]
            for r in dados: r.pop('entrada'); r.pop('chave')
            return 200,paginar(q,dados)
        if caminho=='/pedidos' and metodo=='POST':
            perfil(u,['CLIENTE','ATENDENTE','GERENTE','ADMIN'])
            exigir(isinstance(chave,str) and 1<=len(chave)<=100,'Envie Idempotency-Key')
            entrada=json.dumps(b,sort_keys=True)
            anterior=db.execute('SELECT id,entrada FROM pedidos WHERE cliente_id=? AND chave=?',(u['id'],chave)).fetchone()
            if anterior:
                exigir(anterior['entrada']==entrada,'Chave usada com outro conteudo',409)
                return 200,detalhar(db,anterior['id'])
            exigir(b.get('canalPedido') in CANAIS,'canalPedido obrigatorio ou invalido')
            un=inteiro(b.get('unidadeId'),'unidadeId'); buscar(db,'unidades',un)
            exigir(isinstance(b.get('itens'),list) and 1<=len(b['itens'])<=30,'Itens invalidos')
            itens={}; total=0
            for item in b['itens']:
                exigir(isinstance(item,dict),'Item invalido')
                pr=inteiro(item.get('produtoId'),'produtoId'); qt=inteiro(item.get('quantidade'),'quantidade')
                exigir(pr not in itens,'Produto repetido')
                produto=buscar(db,'produtos',pr); exigir(produto['ativo']==1,'Produto inativo',409)
                est=db.execute('SELECT quantidade FROM estoque WHERE unidade_id=? AND produto_id=?',(un,pr)).fetchone()
                exigir(est is not None and est[0]>=qt,'Estoque insuficiente',409)
                itens[pr]=(qt,produto['preco']); total+=qt*produto['preco']
            pontos=b.get('pontos',0); inteiro(pontos,'pontos',0)
            exigir(pontos==0 or (u['consentimento'] and pontos<=u['pontos'] and pontos*10<=total),'Resgate de pontos invalido',409)
            desconto=pontos*10
            c=db.execute('INSERT INTO pedidos(cliente_id,unidade_id,canalPedido,status,total,desconto,pontos_usados,criado_em,chave,entrada) VALUES(?,?,?,\'AGUARDANDO_PAGAMENTO\',?,?,?,?,?,?)',(u['id'],un,b['canalPedido'],total-desconto,desconto,pontos,agora(),chave,entrada))
            pid=c.lastrowid
            for pr,(qt,preco) in itens.items():
                db.execute('INSERT INTO itens VALUES(?,?,?,?)',(pid,pr,qt,preco))
                db.execute('UPDATE estoque SET quantidade=quantidade-? WHERE unidade_id=? AND produto_id=?',(qt,un,pr))
                db.execute('INSERT INTO movimentos(unidade_id,produto_id,quantidade,motivo,criado_em) VALUES(?,?,?,?,?)',(un,pr,-qt,'PEDIDO '+str(pid),agora()))
            db.execute('UPDATE usuarios SET pontos=pontos-? WHERE id=?',(pontos,u['id']))
            registro(db,u['id'],'PEDIDO_CRIADO',pid)
            return 201,detalhar(db,pid)
        if len(partes)>=2 and partes[0]=='pedidos' and partes[1].isdigit():
            pid=int(partes[1]); pedido=buscar(db,'pedidos',pid); dono(u,pedido)
            if len(partes)==2 and metodo=='GET':
                return 200,detalhar(db,pid)
            if len(partes)==3 and partes[2]=='pagamentos' and metodo=='POST':
                perfil(u,['CLIENTE','ATENDENTE','GERENTE','ADMIN'])
                exigir(b.get('resultado') in ['APROVADO','RECUSADO'],'Resultado invalido')
                anterior=db.execute('SELECT * FROM pagamentos WHERE pedido_id=?',(pid,)).fetchone()
                if anterior:
                    exigir(anterior['status']==b['resultado'],'Pagamento ja processado',409)
                    return 200,json.loads(anterior['payload'])
                exigir(pedido['status']=='AGUARDANDO_PAGAMENTO','Pedido nao pode ser pago',409)
                resultado=solicitar(b['resultado'],pid)
                db.execute('INSERT INTO pagamentos(pedido_id,status,payload,criado_em) VALUES(?,?,?,?)',(pid,resultado['status'],json.dumps(resultado),agora()))
                if resultado['status']=='APROVADO':
                    db.execute("UPDATE pedidos SET status='PAGO' WHERE id=?",(pid,))
                else:
                    cancelar(db,pedido)
                registro(db,u['id'],'PAGAMENTO_'+resultado['status'],pid)
                return 201,resultado
            if len(partes)==3 and partes[2]=='status' and metodo=='PATCH':
                novo=b.get('status')
                if novo=='CANCELADO':
                    perfil(u,['CLIENTE','ATENDENTE','GERENTE','ADMIN'])
                    exigir(pedido['status']=='AGUARDANDO_PAGAMENTO','So cancela antes do pagamento',409)
                    cancelar(db,pedido)
                else:
                    perfil(u,['COZINHA','ATENDENTE','GERENTE','ADMIN'])
                    exigir(TRANSICOES.get(pedido['status'])==novo and novo is not None,'Transicao invalida',409)
                    db.execute('UPDATE pedidos SET status=? WHERE id=?',(novo,pid))
                    if novo=='ENTREGUE':
                        cliente=buscar(db,'usuarios',pedido['cliente_id'])
                        ganho=pedido['total']//100 if cliente['consentimento'] else 0
                        db.execute('UPDATE usuarios SET pontos=pontos+? WHERE id=?',(ganho,cliente['id']))
                        db.execute('UPDATE pedidos SET pontos_ganhos=? WHERE id=?',(ganho,pid))
                registro(db,u['id'],'STATUS_'+str(novo),pid)
                return 200,detalhar(db,pid)
        if caminho=='/auditoria' and metodo=='GET':
            perfil(u,['GERENTE','ADMIN'])
            registro(db,u['id'],'CONSULTA_AUDITORIA','auditoria')
            return 200,paginar(q,[dict(r) for r in db.execute('SELECT * FROM auditoria ORDER BY id')])
        raise Erro(404,'Rota nao encontrada')

def detalhar(db,pid):
    p=buscar(db,'pedidos',pid)
    p.pop('entrada'); p.pop('chave')
    p['itens']=[dict(r) for r in db.execute('SELECT produto_id,quantidade,preco FROM itens WHERE pedido_id=?',(pid,))]
    return p

def cancelar(db,p):
    for item in db.execute('SELECT * FROM itens WHERE pedido_id=?',(p['id'],)).fetchall():
        db.execute('UPDATE estoque SET quantidade=quantidade+? WHERE unidade_id=? AND produto_id=?',(item['quantidade'],p['unidade_id'],item['produto_id']))
        db.execute('INSERT INTO movimentos(unidade_id,produto_id,quantidade,motivo,criado_em) VALUES(?,?,?,?,?)',(p['unidade_id'],item['produto_id'],item['quantidade'],'ESTORNO '+str(p['id']),agora()))
    db.execute('UPDATE usuarios SET pontos=pontos+? WHERE id=?',(p['pontos_usados'],p['cliente_id']))
    db.execute("UPDATE pedidos SET status='CANCELADO' WHERE id=?",(p['id'],))
