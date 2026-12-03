import os
import sqlite3
import hashlib
import secrets
from pathlib import Path

def senha_hash(senha, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', senha.encode(), salt.encode(), 310000).hex()

class Conexao(sqlite3.Connection):
    def __exit__(self, tipo, valor, traceback):
        try:
            return super().__exit__(tipo, valor, traceback)
        finally:
            self.close()

def conectar():
    db = sqlite3.connect(os.environ.get('DB_PATH', 'dados.db'), timeout=15, factory=Conexao)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db

def iniciar():
    with conectar() as db:
        db.executescript(Path(__file__).with_name('001_inicial.sql').read_text(encoding='utf-8'))
        if not db.execute('SELECT 1 FROM usuarios LIMIT 1').fetchone():
            for nome, email, perfil in [('Cliente teste','cliente@teste.local','CLIENTE'), ('Gerente teste','gerente@teste.local','GERENTE'), ('Cozinha teste','cozinha@teste.local','COZINHA')]:
                db.execute('INSERT INTO usuarios(nome,email,senha,perfil,consentimento,consentido_em) VALUES(?,?,?,?,1,CURRENT_TIMESTAMP)', (nome,email,senha_hash('Teste@123'),perfil))
            db.executemany('INSERT INTO unidades(nome) VALUES(?)', [('Matriz',),('Unidade Centro',)])
            db.executemany('INSERT INTO produtos(nome,preco) VALUES(?,?)', [('Cuscuz com queijo',1200),('Suco de caju',600)])
            db.executemany('INSERT INTO estoque VALUES(?,?,?)', [(1,1,50),(1,2,50),(2,1,20),(2,2,20)])
