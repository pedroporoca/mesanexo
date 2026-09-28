# MesaNexo

Sistema em desenvolvimento para organizar o atendimento de um bar: cadastro de produtos e mesas, pedidos, itens, pagamentos e acompanhamento do saldo de cada pedido. O backend usa Django e PostgreSQL. Nesta fase, o fluxo operacional está sendo validado pelo Django Admin; a interface própria, desenhada no Figma, ainda será implementada.

## Funcionalidades atuais

- Cadastro de produtos com nome, preço e indicador de disponibilidade (`ativo`).
- Cadastro de mesas numeradas.
- Pedidos vinculados a mesas, com estados **aberto** e **fechado**.
- Itens com quantidade e preço unitário copiado do produto ao serem criados, preservando o preço registrado no pedido.
- Cálculo de subtotal, total do pedido e valor pago.
- Pagamentos em dinheiro, Pix, cartão de débito e cartão de crédito; um pedido pode receber mais de um pagamento.
- Gerenciamento inicial dessas operações pelo Django Admin.

O fechamento do pedido representa o fim do atendimento da mesa. Um pedido pode ser fechado com saldo pendente, para receber um pagamento posterior. As regras de bloqueio de edição após o fechamento estão em evolução; confira o comportamento da versão atual antes de usar dados reais.

## Tecnologias

- Python e Django 5.2
- PostgreSQL
- `psycopg` para conexão com o banco
- `python-dotenv` para carregar variáveis locais do arquivo `.env`

## Configuração local

### 1. Pré-requisitos

Instale Python, PostgreSQL e Git. No openSUSE Tumbleweed, os pacotes do banco podem ser instalados com:

```bash
sudo zypper install postgresql postgresql-server
sudo systemctl enable --now postgresql
```

Crie uma role `mesanexo` com senha e um banco `mesanexo` pertencente a essa role. Se o seu PostgreSQL usa autenticação `ident` em `127.0.0.1`, configure a regra local em `pg_hba.conf` para autenticação por senha antes de testar a conexão. Não é necessário expor o banco à rede para executar o Django nesta máquina.

Teste a conexão:

```bash
psql -h 127.0.0.1 -U mesanexo -d mesanexo -W
```

Use `\q` para sair do `psql`.

### 2. Ambiente Python

Na pasta que contém `manage.py`:

```bash
python -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

Se `requirements.txt` ainda não estiver no repositório, instale as dependências usadas atualmente e registre suas versões nele:

```bash
python -m pip install 'Django>=5.2,<5.3' 'psycopg[binary]' python-dotenv
```

### 3. Variáveis de ambiente

Crie `.env` ao lado de `manage.py`:

```dotenv
DB_PASSWORD=sua_senha_local_do_postgresql
```

O arquivo `settings.py` deve carregar esse arquivo após definir `BASE_DIR` e antes de configurar `DATABASES`:

```python
import os
from dotenv import load_dotenv

load_dotenv(BASE_DIR / ".env")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "mesanexo",
        "USER": "mesanexo",
        "PASSWORD": os.environ["DB_PASSWORD"],
        "HOST": "127.0.0.1",
        "PORT": "5432",
    }
}
```

Para exibir os horários no fuso do bar, configure também:

```python
TIME_ZONE = "America/Recife"
USE_TZ = True
```

Cada desenvolvedor mantém seu próprio `.env`. Não publique senhas no repositório.

### 4. Banco e servidor

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Abra `http://127.0.0.1:8000/admin/`. `createsuperuser` só é necessário quando o banco ainda não contém uma conta administrativa. Se você importou dados de outro banco com essa conta, use o login existente.

## Fluxo no Admin

1. Cadastre produtos e mesas.
2. Crie um pedido para uma mesa.
3. Abra o pedido pelo ID e adicione produtos e quantidades.
4. Salve para ver preços copiados e valores calculados.
5. Registre um ou mais pagamentos. O valor pago pode ser inferior ao total.
6. Feche o pedido quando encerrar o atendimento da mesa; o saldo pode continuar pendente.

## Migração de um banco SQLite existente

Faça uma cópia de segurança do `db.sqlite3`. **Antes de alterar o backend para PostgreSQL** no `settings.py`, exporte os registros do banco antigo:

```bash
python manage.py dumpdata --exclude contenttypes --exclude auth.permission \
  --natural-foreign --natural-primary --indent 2 --output dados-sqlite.json
```

Depois de configurar um banco PostgreSQL vazio:

```bash
python manage.py migrate
python manage.py loaddata dados-sqlite.json
```

Confira usuários, produtos, mesas, itens e pagamentos no Admin antes de considerar a migração concluída. A exportação contém dados do sistema e não deve entrar no Git.

## Arquivos locais

O `.gitignore` deve conter ao menos:

```gitignore
.env
.env.*
!.env.example
venv/
.venv/
*.sqlite3
*.sqlite3.*
dados-sqlite.json
__pycache__/
*.py[cod]
```

Se algum desses arquivos já era rastreado, incluí-lo no `.gitignore` não o remove do índice. Use `git rm --cached CAMINHO_DO_ARQUIVO` e depois faça um commit. Esse comando preserva o arquivo local.

## Próximas etapas

- Consolidar as regras para pedidos fechados: itens e dados do pedido somente para consulta, com inclusão de pagamentos posteriores.
- Registrar a data de fechamento e tornar visível o saldo pendente.
- Construir a interface responsiva conforme o protótipo no Figma.
- Criar acesso individual e permissões para atendimento e caixa.
- Adicionar resumo diário de recebimentos e testes das regras de negócio.
- Preparar deploy com HTTPS, PostgreSQL de produção, backups e variáveis de ambiente próprias.

> Este README descreve a estrutura discutida até agora. Atualize a seção de funcionalidades e os comandos de instalação conforme o código efetivamente versionado evoluir.
