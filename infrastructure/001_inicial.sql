CREATE TABLE IF NOT EXISTS usuarios (
 id INTEGER PRIMARY KEY, nome TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 senha TEXT NOT NULL, perfil TEXT NOT NULL CHECK(perfil IN ('CLIENTE','ATENDENTE','COZINHA','GERENTE','ADMIN')),
 consentimento INTEGER NOT NULL DEFAULT 0, consentido_em TEXT, pontos INTEGER NOT NULL DEFAULT 0 CHECK(pontos>=0)
);
CREATE TABLE IF NOT EXISTS sessoes (
 token TEXT PRIMARY KEY, usuario_id INTEGER NOT NULL REFERENCES usuarios(id), expira INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS unidades (id INTEGER PRIMARY KEY, nome TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS produtos (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, preco INTEGER NOT NULL CHECK(preco>0), ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS estoque (
 unidade_id INTEGER REFERENCES unidades(id), produto_id INTEGER REFERENCES produtos(id),
 quantidade INTEGER NOT NULL CHECK(quantidade>=0), PRIMARY KEY(unidade_id,produto_id)
);
CREATE TABLE IF NOT EXISTS pedidos (
 id INTEGER PRIMARY KEY, cliente_id INTEGER NOT NULL REFERENCES usuarios(id), unidade_id INTEGER NOT NULL REFERENCES unidades(id),
 canalPedido TEXT NOT NULL CHECK(canalPedido IN ('APP','TOTEM','BALCAO','PICKUP','WEB')),
 status TEXT NOT NULL, total INTEGER NOT NULL CHECK(total>=0), desconto INTEGER NOT NULL DEFAULT 0,
 pontos_usados INTEGER NOT NULL DEFAULT 0, pontos_ganhos INTEGER NOT NULL DEFAULT 0,
 criado_em TEXT NOT NULL, chave TEXT NOT NULL, entrada TEXT NOT NULL, UNIQUE(cliente_id,chave)
);
CREATE TABLE IF NOT EXISTS itens (
 pedido_id INTEGER REFERENCES pedidos(id), produto_id INTEGER REFERENCES produtos(id),
 quantidade INTEGER NOT NULL CHECK(quantidade>0), preco INTEGER NOT NULL, PRIMARY KEY(pedido_id,produto_id)
);
CREATE TABLE IF NOT EXISTS pagamentos (
 id INTEGER PRIMARY KEY, pedido_id INTEGER NOT NULL UNIQUE REFERENCES pedidos(id),
 status TEXT NOT NULL, payload TEXT NOT NULL, criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movimentos (
 id INTEGER PRIMARY KEY, unidade_id INTEGER REFERENCES unidades(id), produto_id INTEGER REFERENCES produtos(id),
 quantidade INTEGER NOT NULL, motivo TEXT NOT NULL, criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auditoria (
 id INTEGER PRIMARY KEY, usuario_id INTEGER REFERENCES usuarios(id), acao TEXT NOT NULL, recurso TEXT NOT NULL, criado_em TEXT NOT NULL
);
