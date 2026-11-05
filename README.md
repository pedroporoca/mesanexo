# 🍽️ MesaNexo

[![Django](https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16+-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![DRF](https://img.shields.io/badge/Django_REST_Framework-3.15-red?style=for-the-badge&logo=django&logoColor=white)](https://www.django-rest-framework.org/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)

**MesaNexo** é um sistema moderno e intuitivo para gestão de mesas, comandas, pedidos e pagamentos projetado especificamente para bares e restaurantes. Desenvolvido em Django com foco em estabilidade, segurança por perfil de acesso e agilidade operacional.

---

## 📌 Sumário

- [Visão Geral e Funcionalidades](#-visão-geral-e-funcionalidades)
- [Arquitetura de Perfis e Permissões (RBAC)](#-arquitetura-de-perfis-e-permissões-rbac)
- [Estrutura do Projeto](#-estrutura-do-projeto)
- [Requisitos de Sistema](#-requisitos-de-sistema)
- [Como Executar](#-como-executar)
  - [Opção 1: Docker Compose](#opção-1-com-docker-compose)
  - [Opção 2: Instalação Manual no Host](#opção-2-instalação-manual-no-host)
- [Variáveis de Ambiente](#-variáveis-de-ambiente)
- [Endpoints da API REST](#-endpoints-da-api-rest)
- [Impressão de Comandas e Conta](#-impressão-de-comandas-e-conta)
- [Suíte de Testes](#-suíte-de-testes)
- [Deploy em produção (VPS Hostinger KVM2)](#-deploy-em-produção-vps-hostinger-kvm2)
- [Boas Práticas e Segurança](#-boas-práticas-e-segurança)

---

## 🚀 Visão Geral e Funcionalidades

- **🪑 Gestão Dinâmica de Mesas**:
  - Visualização em cards com status em tempo real (livre, ocupada, com pedidos abertos).
  - Abertura rápida de pedidos vinculados à mesa.
  - Liberação imediata da mesa após encerramento do pedido.

- **📦 Cardápio Inteligente & Controle de Estoque**:
  - Cadastro de produtos com preço, status (ativo/inativo) e controle de estoque.
  - Upload manual de fotos e busca automática de imagens da web integrada.

- **📝 Fluxo de Pedidos e Comandas**:
  - Adição incremental de itens aos pedidos abertos.
  - Ajuste de quantidades e remoção de itens com recálculo automático de totais.
  - Histórico de itens e status de impressão para cozinha/bar.

- **💳 Pagamentos e Caixa Flexível**:
  - Suporte a múltiplas formas de pagamento: **Dinheiro**, **Pix**, **Cartão de Débito** e **Cartão de Crédito**.
  - Suporte a pagamentos parciais (divisão de conta) e quitação posterior.
  - Fechamento seguro de pedidos com validação de saldo.

- **🖨️ Impressão Térmica Operacional**:
  - **Via da Cozinha/Bar**: Emite apenas itens novos ainda não impressos.
  - **Pré-conta do Cliente**: Extrato detalhado com subtotal, pagamentos já efetuados e saldo a pagar.

- **📊 Relatório Financeiro Diário**:
  - Consolidação dos recebimentos do dia agrupados por método de pagamento.

---

## 👥 Arquitetura de Perfis e Permissões (RBAC)

O MesaNexo implementa controle de acesso rigoroso no backend. As permissões são validadas tanto na renderização das interfaces quanto no nível das rotas e requisições HTTP:

| Perfil | Ações Autorizadas | Telas com Acesso |
| :--- | :--- | :--- |
| **Administrador** | Acesso total: gerenciamento de produtos, colaboradores, mesas, pedidos e relatórios financeiros diários. | Todas (`/`, `/mesas/`, `/pedidos/`, `/produtos/`, `/usuarios/`, `/relatorio/`, `/admin/`) |
| **Atendimento** | Visualização de mesas/pedidos, abertura de novos pedidos e lançamento/alteração de itens em comandas abertas. | `/`, `/mesas/`, `/pedidos/` |
| **Caixa** | Consulta de mesas e pedidos, registro de recebimentos/pagamentos e fechamento de pedidos. | `/`, `/mesas/`, `/pedidos/` |

> 🛡️ **Segurança em primeiro lugar**: Chamadas não autorizadas a rotas restritas retornam `HTTP 403 Forbidden`. Todas as operações de escrita exigem `POST` autenticado com proteção anti-CSRF.

---

## 📂 Estrutura do Projeto

```text
mesanexo/
├── config/                 # Configurações centrais do Django
│   ├── settings.py         # Configuração principal (PostgreSQL, WhiteNoise, DRF)
│   ├── test_settings.py    # Configurações isoladas para testes rápidos (SQLite em memória)
│   ├── urls.py             # Roteador principal de URLs
│   └── wsgi.py             # Entrada WSGI para servidores como Gunicorn
├── pedidos/                # Aplicação principal de negócio
│   ├── api_urls.py         # Roteamento dos endpoints REST
│   ├── api_views.py        # ViewSets e endpoints da API
│   ├── forms.py            # Formulários de validação
│   ├── image_search.py     # Integração para busca de imagens de produtos
│   ├── models.py           # Modelos de dados (Mesa, Pedido, ItemPedido, Pagamento, Produto)
│   ├── serializers.py      # Serializadores do Django REST Framework
│   ├── tests.py            # Testes automatizados de permissão e regras de negócio
│   └── views.py            # Lógica das telas web operacionais
├── templates/              # Templates HTML renderizados pelo Django
│   ├── base.html           # Layout base responsivo
│   ├── pedidos/            # Telas operacionais (mesas, pedidos, produtos, relatórios, usuários)
│   └── registration/       # Tela de login
├── staticfiles/            # Arquivos estáticos coletados para produção
├── Dockerfile              # Imagem Docker otimizada da aplicação
├── entrypoint.sh           # Script de inicialização automática (aguarda DB, migra e configura perfis)
├── docker-compose.yml      # Django/Gunicorn e PostgreSQL para produção
└── requirements.txt        # Dependências Python do projeto
```

---

## 💻 Requisitos de Sistema

- **Python**: versão `3.12` ou superior (compatível com Django 5.2)
- **Banco de Dados**: PostgreSQL 15+ (quando executado localmente sem Docker)
- **Docker & Docker Compose** (ou Podman / podman-compose) para execução containerizada

---

## 🛠️ Como Executar

### Opção 1: Docker Compose

O Compose do repositório está configurado para produção e espera o domínio público e variáveis secretas. Siga o [guia de deploy no VPS](#-deploy-em-produção-vps-hostinger-kvm2). Para desenvolvimento local, use a instalação manual abaixo.

---

### Opção 2: Instalação Manual no Host

1. **Crie e ative o ambiente virtual:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # No Windows: .venv\Scripts\activate
   ```

2. **Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure as variáveis de ambiente:**
   ```bash
   cp .env.example .env
   ```
   *Edite o arquivo `.env` com os dados do seu banco PostgreSQL local.*

4. **Execute as migrações e inicialize os perfis:**
   ```bash
   python manage.py migrate
   python manage.py configurar_perfis
   ```

5. **Crie o superusuário e inicie o servidor:**
   ```bash
   python manage.py createsuperuser
   python manage.py runserver
   ```

   Abra [http://127.0.0.1:8000/entrar/](http://127.0.0.1:8000/entrar/) no navegador.

---

## ⚙️ Variáveis de Ambiente

As principais configurações podem ser ajustadas via arquivo `.env` ou variáveis de ambiente do sistema:

| Variável | Descrição | Exemplo Padrão |
| :--- | :--- | :--- |
| `DATABASE_URL` | String de conexão completa com o banco de dados | `postgres://user:pass@host:5432/mesanexo` |
| `DB_NAME` | Nome da base de dados PostgreSQL | `mesanexo` |
| `DB_USER` | Usuário do banco de dados | `mesanexo` |
| `DB_PASSWORD` | Senha do usuário do banco | `mesanexo_dev_password` |
| `DB_HOST` | Endereço do host do banco | `127.0.0.1` (ou `db` no Docker) |
| `DB_PORT` | Porta de conexão do banco | `5432` |
| `DEBUG` | Modo de depuração do Django | `True` (dev) / `False` (prod) |
| `SECRET_KEY` | Chave criptográfica única da aplicação | `sua-chave-secreta-aqui` |
| `ALLOWED_HOSTS` | Hosts permitidos separados por vírgula | `localhost,127.0.0.1,0.0.0.0,web` |

---

## 🔌 Endpoints da API REST

O sistema disponibiliza uma API RESTful completa via Django REST Framework:

| Método | Endpoint | Descrição | Permissão |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/produtos/` | Lista todos os produtos cadastrados | Leitura pública ou autenticada |
| `POST` | `/api/produtos/` | Cadastra novo produto | Administrador (`add_produto`) |
| `GET` | `/api/produtos/{id}/` | Detalhes de um produto específico | Leitura |
| `PUT/PATCH` | `/api/produtos/{id}/` | Atualiza dados do produto | Administrador (`change_produto`) |
| `DELETE` | `/api/produtos/{id}/` | Remove um produto | Administrador (`delete_produto`) |
| `POST` | `/api/produtos/{id}/alterar-foto/` | Atualiza arquivo de foto ou URL manual | Administrador (`change_produto`) |
| `POST` | `/api/produtos/{id}/buscar-foto-auto/` | Busca e vincula automaticamente uma imagem da web | Administrador (`change_produto`) |
| `GET/POST`| `/api/produtos/buscar-imagens/?q=...` | Pesquisa sugestões de imagens na web pelo termo | Autenticado |

---

## 🖨️ Impressão de Comandas e Conta

O MesaNexo possui rotas dedicadas e layouts formatados para impressoras térmicas (58mm / 80mm):

- **Impressão para Cozinha (`/pedidos/<id>/imprimir-cozinha/`)**:
  - Imprime a via dos pratos e bebidas com observações de quantidade.
  - Marca automaticamente os itens impressos como `impresso=True`, evitando que saiam repetidos em pedidos adicionais.
- **Conferência de Conta (`/pedidos/<id>/imprimir-conta/`)**:
  - Emite o extrato discriminado para o cliente com subtotal, discriminação de formas de pagamento e saldo restante.

---

## 🧪 Suíte de Testes

Os testes automatizados utilizam uma configuração isolada com banco de dados SQLite em memória (`config.test_settings`), garantindo velocidade e zero impacto no banco local ou de produção:

```bash
# Executando a suíte de testes:
python manage.py test --settings=config.test_settings
```

**Cenários cobertos pelos testes:**
- Autenticação, login e logout com redirecionamento de rotas.
- Barreira de segurança e restrição de acesso entre perfis (Atendimento vs. Caixa vs. Admin).
- Bloqueio de inserção de itens após o encerramento do pedido.
- Fechamento com saldo pendente e pagamentos efetuados posteriormente.
- Gestão de usuários, alteração de status e redefinição individual de senhas.
- Idempotência do comando de sincronização de perfis (`configurar_perfis`).

---

## 🚀 Deploy em produção (VPS Hostinger KVM2)

O `docker-compose.yml` sobe Django/Gunicorn e PostgreSQL. O app publica a porta `8000` apenas em `127.0.0.1`; o Nginx do CloudPanel faz o proxy HTTPS. PostgreSQL não publica porta externa. Fotos ficam em `./media` no host, e o banco no volume persistente `postgres_data`.

1. Aponte o registro DNS `A` do seu domínio para o IPv4 do VPS. No CloudPanel, crie um site do tipo **Reverse Proxy** apontando para `http://127.0.0.1:8000` e emita/ative o certificado SSL para o domínio.
2. No Vhost Editor desse site, confirme que o proxy encaminha `Host` e `X-Forwarded-Proto` (com o valor `$scheme`). Adicione este bloco dentro do `server` para as imagens enviadas pelo app:
   ```nginx
   location ^~ /media/ {
       alias /opt/mesanexo/media/;
       expires 7d;
       add_header Cache-Control "public";
   }
   ```
   O exemplo pressupõe que o repositório estará em `/opt/mesanexo`; ajuste o caminho `alias` se usar outro diretório. O CloudPanel documenta o [Vhost Editor](https://www.cloudpanel.io/docs/v2/frontend-area/vhost/) para regras de proxy e as [configurações de Reverse Proxy](https://www.cloudpanel.io/docs/v2/frontend-area/settings/).
3. Instale Docker Engine e o plugin Docker Compose no VPS, conecte por SSH e clone este repositório em `/opt/mesanexo`.
4. Na pasta do projeto, crie as variáveis de produção:
   ```bash
   sudo mkdir -p /opt/mesanexo/media
   sudo chown 10001:10001 /opt/mesanexo/media
   cp .env.production.example .env
   nano .env
   ```
   Substitua `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SECRET_KEY` e `DB_PASSWORD` por valores reais. Para incluir `www`, liste os dois hosts em `ALLOWED_HOSTS` e as duas origens HTTPS em `CSRF_TRUSTED_ORIGINS`. Gere chaves aleatórias com `openssl rand -base64 48`.
5. Inicie a aplicação:
   ```bash
   docker compose up -d --build
   docker compose exec web python manage.py createsuperuser
   ```
6. Acesse `https://seu-dominio`. Para publicar uma atualização, execute `git pull` e `docker compose up -d --build`; a inicialização aplica migrações e sincroniza os perfis.

Faça backups regulares do PostgreSQL e mantenha cópia do volume `postgres_data` e da pasta `/opt/mesanexo/media`. Os dados persistem entre atualizações, mas cópias no mesmo VPS não substituem um backup fora do servidor.

---

## 🔒 Boas Práticas e Segurança

1. **Gestão de Contas**: Crie contas individuais para cada operador pelo menu **Usuários → Novo Colaborador**. Nunca compartilhe a conta de superusuário no dia a dia.
2. **Ambiente de Produção**:
   - Defina `DEBUG=False`.
   - Gere uma `SECRET_KEY` forte e exclusiva.
   - Configure os domínios corretos em `ALLOWED_HOSTS`.
   - Ative certificados HTTPS/SSL.
3. **Backup**: Mantenha rotinas periódicas de dump do banco PostgreSQL (`pg_dump`).

---

Desenvolvido para máxima eficiência na operação de salão, bar e caixa.

