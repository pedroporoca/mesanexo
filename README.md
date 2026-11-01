# MesaNexo

Sistema Django para mesas, pedidos e pagamentos de um bar. Esta versão adiciona uma interface operacional simples, login individual e permissões por perfil. O visual funcional pode ser substituído pelo protótipo do Figma sem alterar as regras de acesso das views.

## Requisitos

- Python compatível com Django 5.2
- PostgreSQL local em execução, banco `mesanexo` e role `mesanexo` com senha

O projeto incluído neste pacote usa `config/` para configuração e `pedidos/` como app. O ZIP recebido não tinha `manage.py` e trazia os arquivos do app na raiz; esta versão recompõe a estrutura padrão.

## Instalação e Execução

### Opção 1: Com Docker / Podman (Recomendado)

O projeto inclui configuração pronta com container para a aplicação Django e container para o PostgreSQL.

1. Inicie todos os serviços:
```bash
# Com Docker:
docker compose up -d --build

# Ou com Podman (nativo no Fedora):
podman-compose up -d --build
```

O script de inicialização (`entrypoint.sh`) aguarda o banco ficar pronto, executa as migrações (`migrate`) e configura os perfis automaticamente (`configurar_perfis`).

2. Crie o superusuário inicial (apenas na primeira vez):
```bash
docker compose exec web python manage.py createsuperuser
# ou com podman:
podman-compose exec web python manage.py createsuperuser
```

3. Acesse a aplicação em: `http://127.0.0.1:8000/entrar/`

4. Para parar os containers:
```bash
docker compose down
# ou:
podman-compose down
```

---

### Opção 2: Instalação Manual no Host

No diretório deste README:

```bash
python -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Edite `.env` com as configurações do PostgreSQL local em `127.0.0.1:5432`:

```bash
python manage.py migrate
python manage.py configurar_perfis
python manage.py runserver
```

Abra `http://127.0.0.1:8000/entrar/`. Crie o superusuário inicial com `python manage.py createsuperuser`.

O comando `configurar_perfis` é idempotente: pode ser executado novamente após atualizações. Ele sincroniza as permissões dos três grupos, portanto substitui alterações manuais feitas **nesses grupos**.

## Perfis

| Perfil | Interface e ações autorizadas |
| --- | --- |
| Administrador | Produtos, usuários, mesas, pedidos e resumo diário de pagamentos. Pode cadastrar colaboradores e atribuir um dos três perfis. |
| Atendimento | Consulta mesas e pedidos, abre pedidos e adiciona itens aos pedidos abertos. |
| Caixa | Consulta mesas e pedidos, registra pagamentos e fecha pedidos. Pode registrar pagamento após o fechamento. |

As rotas verificam as permissões no servidor. Os menus e formulários também são ocultados conforme o perfil, mas ocultar um botão não é a medida de segurança. Uma chamada direta sem a permissão recebe HTTP 403; ações de gravação aceitam somente POST com CSRF.

O encerramento de um pedido libera a mesa mesmo se houver saldo pendente. Os itens deixam de ser lançados pela interface própria após o fechamento. Os pagamentos continuam permitidos e os já registrados aparecem no histórico. As regras atuais do Django Admin foram preservadas; o usuário comum criado pela interface não recebe `is_staff` e usa apenas as telas próprias.

## Contas individuais

Entre como superusuário ou Administrador, abra **Usuários → Novo colaborador**, escolha um perfil e defina uma senha inicial individual. A pessoa entra com seu próprio nome de usuário. Não compartilhe a conta de superusuário para atendimento diário.

O cadastro nesta etapa permite criar e consultar contas. Alteração de senha, desativação e auditoria detalhada podem ser adicionadas ao fluxo de gestão de usuários em seguida. O superusuário ainda pode administrar contas no Django Admin.

## Telas e rotas

- `/entrar/` e `/sair/`: login e logout (logout por formulário POST).
- `/`: início com atalhos permitidos.
- `/mesas/`: mesas e abertura de pedido.
- `/pedidos/` e `/pedidos/<id>/`: consulta, itens, pagamentos e fechamento.
- `/produtos/`: consulta, criação e edição.
- `/usuarios/`: consulta e criação de contas.
- `/relatorio/`: recebimentos registrados hoje por forma de pagamento.
- `/admin/`: administração Django para superusuário/staff autorizado.

O relatório de hoje soma **pagamentos registrados hoje**, inclusive de pedidos antigos. Não soma pedidos ainda não pagos.

## Testes

Os testes de autorização usam um banco SQLite em memória isolado, sem acessar o PostgreSQL local:

```bash
python manage.py test --settings=config.test_settings
```

Eles cobrem login/logout, restrições entre Atendimento e Caixa, fechamento com saldo pendente, pagamento posterior, criação de conta individual e configuração repetida dos grupos.

## Antes do deploy

O `settings.py` recebido contém `DEBUG=True`, `ALLOWED_HOSTS=[]` e uma chave de desenvolvimento. Configure esses valores e as credenciais por ambiente, HTTPS, arquivos estáticos, backup do PostgreSQL e teste de restauração antes de usar o sistema no bar. Nenhum banco, `.env` ou senha está incluído neste pacote.
