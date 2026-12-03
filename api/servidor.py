import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
from application.servico import executar
from domain.regras import Erro, agora

class Handler(BaseHTTPRequestHandler):
    def log_message(self, formato, *args):
        pass

    def responder(self, status, dados, tipo='application/json; charset=utf-8'):
        corpo=dados.encode() if isinstance(dados,str) else json.dumps(dados,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',tipo)
        self.send_header('Content-Length',str(len(corpo)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(corpo)

    def tratar(self):
        caminho=urlsplit(self.path).path
        try:
            if self.command=='GET' and caminho=='/openapi.json':
                return self.responder(200,json.loads((Path(__file__).resolve().parents[1]/'docs/openapi.json').read_text(encoding='utf-8')))
            if self.command=='GET' and caminho=='/docs':
                return self.responder(200,(Path(__file__).resolve().parents[1]/'docs/swagger.html').read_text(encoding='utf-8'),'text/html; charset=utf-8')
            tamanho=int(self.headers.get('Content-Length','0'))
            if tamanho<0 or tamanho>65536: raise Erro(422,'Corpo muito grande')
            b=json.loads(self.rfile.read(tamanho)) if tamanho else {}
            if not isinstance(b,dict): raise Erro(422,'Envie um objeto JSON')
            q={k:v[0] for k,v in parse_qs(urlsplit(self.path).query).items()}
            auth=self.headers.get('Authorization','')
            token=auth[7:] if auth.startswith('Bearer ') else ''
            status,dados=executar(self.command,caminho,b,q,token,self.headers.get('Idempotency-Key',''))
            self.responder(status,dados)
        except Erro as e:
            self.responder(e.status,{'error':'ERRO_'+str(e.status),'message':e.mensagem,'details':[],'timestamp':agora(),'path':caminho})
        except (ValueError,TypeError,KeyError):
            self.responder(422,{'error':'ERRO_422','message':'Dados invalidos','details':[],'timestamp':agora(),'path':caminho})
        except Exception:
            logging.exception('Falha interna')
            self.responder(500,{'error':'ERRO_500','message':'Falha interna','details':[],'timestamp':agora(),'path':caminho})

    do_GET=tratar
    do_POST=tratar
    do_PATCH=tratar
    do_DELETE=tratar

def servidor(host,porta):
    return ThreadingHTTPServer((host,porta),Handler)
