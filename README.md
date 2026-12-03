# Raízes do Nordeste

RODRIGO BRIAN BEZERRA ARAÚJO  
RU: 5053607

API simples para uma rede de lanchonetes. Fluxo principal: pedido, pagamento mock, preparo e entrega. Código com poucos comentários.

## Rodar

Precisa de Python 3.11 ou superior. SQLite já vem com Python. Não precisa instalar pacote nem servidor de banco. O relatório em PDF já está pronto; ReportLab não é dependência da API.

Abra o terminal na pasta do projeto:

```powershell
python --version
python main.py
```

Se no Windows o comando for `py`, use `py main.py`. A migração `infrastructure/001_inicial.sql` é aplicada automaticamente e cria o banco `dados.db`. O seed entra somente se não houver usuários. Não apague o banco de uso real.

Configuração opcional: `.env.example` mostra os nomes. O projeto não carrega `.env` sozinho. No PowerShell:

```powershell
$env:DB_PATH='dados.db'
$env:HOST='127.0.0.1'
$env:PORT='8000'
python main.py
```

Swagger: http://127.0.0.1:8000/docs  
Contrato: http://127.0.0.1:8000/openapi.json  
O Swagger usa arquivos do unpkg e precisa de internet no navegador. O contrato JSON e a API funcionam sem isso. A aplicação é local, sem deploy público.

## Dados de demonstração

Senha de todos: `Teste@123`.

| Perfil | E-mail |
|---|---|
| CLIENTE | cliente@teste.local |
| GERENTE | gerente@teste.local |
| COZINHA | cozinha@teste.local |

São contas fictícias para teste local. Cadastro público sempre cria CLIENTE. Não envie senhas reais. Matriz: unidade 1. Centro: unidade 2. Produto 1: cuscuz, 1200 centavos. Produto 2: suco, 600 centavos.

Faça `POST /auth/login` e use `Authorization: Bearer TOKEN`. O token é aleatório, expira em uma hora e apenas o hash fica no banco. Logout revoga o token. `POST /auth/refresh` exige um token ainda válido, retorna outro token e revoga o anterior na mesma transação. Não existe refresh token de longa duração; após expirar, faça login novamente.

## Testes

```powershell
python tests/testar.py
```

Os 70 cenários fazem requisições HTTP reais em localhost com banco temporário novo, validam retornos e integridade de chaves estrangeiras. Não usam nem alteram dados.db. Saídas: `docs/evidencias-testes.json` e `docs/postman_collection.json`.

Para Postman, importe `docs/postman_collection.json`. Execute a coleção inteira em ordem com uma API de demonstração em banco novo e porta 8000. Use, por exemplo, `$env:DB_PATH='postman-novo.db'` antes de iniciar. Escolha um nome de banco ainda não usado. Os IDs do seed são assumidos pela coleção. Os logins preenchem tokens e a criação preenche IDs de pedidos. Para repetir a coleção use outro banco novo e limpe as variáveis da coleção. A coleção contém os 70 cenários, verifica códigos, erros padronizados, estados, valores, estoque, pontos e auditoria.

Opcional, com Node.js/npm instalado, a mesma coleção pode ser executada por `npx --yes newman run docs/postman_collection.json` enquanto a API roda em banco novo. O JSON de evidências contém a pré-condição, a entrada, a chave de idempotência, a resposta e o resultado de cada teste. A execução Newman registrada em `docs/newman-resultados.xml` passou nas 70 requisições e 132 verificações.

## Regras

- Dinheiro em centavos inteiros. O preço é lido do banco, sem aceitar total enviado pelo cliente.
- canalPedido é obrigatório: APP, TOTEM, BALCAO, PICKUP ou WEB. Há filtro em GET /pedidos?canalPedido=TOTEM.
- Criação exige `Idempotency-Key`. Repetir a chave com o mesmo corpo retorna o pedido; corpo diferente gera 409. A chave pertence ao usuário.
- Estoque é reservado na criação. Recusa de pagamento ou cancelamento antes de pagar devolve estoque e pontos reservados na mesma transação.
- Mock aceita APROVADO ou RECUSADO. Resposta traz referência e payload; não cobra dinheiro. Recusa é uma resposta HTTP 201 com status RECUSADO e pedido cancelado. Não permite nova tentativa no mesmo pedido cancelado.
- Status: AGUARDANDO_PAGAMENTO -> PAGO -> EM_PREPARO -> PRONTO -> ENTREGUE. Cancelamento manual só antes do pagamento. Reembolso de pedido pago é proposta futura.
- Cliente consulta somente seus pedidos. Equipe tem acesso operacional. Cozinha só avança status; gerente administra estoque, produtos e auditoria. Não há restrição de equipe por unidade nesta versão.
- Fidelidade: com consentimento, ganha 1 ponto a cada real inteiro do total na entrega. Cada ponto resgatado desconta 10 centavos. Pontos ficam reservados na criação. Não há saldo negativo nem crédito repetido na mesma entrega.
- Produtos possuem cadastro, consulta, alteração, desativação e reativação. DELETE faz exclusão lógica, preservando o histórico. Produtos inativos não aparecem no cardápio e não podem ser vendidos. Gestores consultam inativos pelo ID. Unidades possuem cadastro, consulta e alteração de nome; exclusão não foi implementada para preservar vínculos de pedidos e estoque.
- GET /fidelidade/historico mostra os pedidos do usuário com pontos ganhos/usados e seu status. Pedido cancelado mantém a informação do resgate original no histórico, mas o saldo já foi devolvido. Não é um extrato contábil de eventos.
- Promoção proposta: 10% no cuscuz em dias definidos por unidade, sem acumular com resgate. Não implementada, atendendo à alternativa de documentação do roteiro. Exclusão de conta e reembolso ficam como evolução.

## Camadas e banco

`domain`: validações e transições. `application`: casos de uso. `infrastructure`: SQLite, migração, hash e gateway mock. `api`: HTTP e erros. O SQL fica no serviço para manter o projeto pequeno; um repositório separado é uma melhoria possível.

Tabelas: usuarios, sessoes, unidades, produtos, estoque, pedidos, itens, pagamentos, movimentos, auditoria. `docs/diagramas.pdf` mostra DER, casos de uso, classes e sequência. Há PK/FK, UNIQUE e CHECK. Transações BEGIN IMMEDIATE serializam alterações de estoque. SQLite é adequado ao exercício local; testes de carga e alta disponibilidade não foram feitos.

## Privacidade e segurança

Coleta nome, e-mail e senha para cadastro/autenticação e operação dos pedidos. Base legal proposta para cadastro/pedido: execução de contrato. Fidelidade opcional usa consentimento específico, com data e revogação via API. Não coleta CPF, cartão ou endereço. Senha com PBKDF2-SHA256, salt individual e 310 mil iterações; hash não aparece em respostas. Sessões guardam hash do token e expiração. Auditoria registra IDs, ação e recurso, sem senha/token ou corpo de requisição.

O acesso ao perfil e à auditoria é registrado. Estratégia proposta de retenção: expirar sessões após uma hora, revisar/anônimizar dados de conta inativa após 180 dias e revisar logs após 90 dias, preservando obrigações aplicáveis. Rotina automática de expurgo/anônimização não foi implementada. Revogar consentimento interrompe novos ganhos e resgates; não apaga histórico de pedidos. HTTPS, limitação de tentativas de login, gestão de segredos, escopo por unidade e revisão jurídica seriam necessários antes de uso real. Servidor HTTP da biblioteca padrão é usado apenas na demonstração local.

## Entrega

PDF: `5053607_Projeto_Back_End.pdf`. Código e anexos estão no ZIP.

Repositório público: https://github.com/RodrigoBrianDEV/REDE-RAIZES-DO-NORDESTE

Coleção Postman: https://github.com/RodrigoBrianDEV/REDE-RAIZES-DO-NORDESTE/blob/main/docs/postman_collection.json

Contrato OpenAPI: https://github.com/RodrigoBrianDEV/REDE-RAIZES-DO-NORDESTE/blob/main/docs/openapi.json

Swagger tem a URL local indicada acima. O código é executado localmente; não há deploy da API.

