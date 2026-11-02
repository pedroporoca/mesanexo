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
  - [Opção 1: Com Docker / Podman (Recomendado)](#opção-1-com-docker--podman-recomendado)
  - [Opção 2: Instalação Manual no Host](#opção-2-instalação-manual-no-host)
- [Variáveis de Ambiente](#-variáveis-de-ambiente)
- [Endpoints da API REST](#-endpoints-da-api-rest)
- [Impressão de Comandas e Conta](#-impressão-de-comandas-e-conta)
- [Suíte de Testes](#-suíte-de-testes)
- [Deploy em Produção (Render / Cloud)](#-deploy-em-produção-render--cloud)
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
├── docker-compose.yml      # Orquestração do app Django + banco PostgreSQL
├── entrypoint.sh           # Script de inicialização automática (aguarda DB, migra e configura perfis)
├── build.sh                # Script de compilação para plataformas PaaS (Render)
└── requirements.txt        # Dependências Python do projeto
```

---

## 💻 Requisitos de Sistema

- **Python**: versão `3.12` ou superior (compatível com Django 5.2)
- **Banco de Dados**: PostgreSQL 15+ (quando executado localmente sem Docker)
- **Docker & Docker Compose** (ou Podman / podman-compose) para execução containerizada

---

## 🛠️ Como Executar

### Opção 1: Com Docker / Podman (Recomendado)

Esta opção inicializa automaticamente o banco de dados PostgreSQL e o servidor web Django, aplicando todas as migrações e sincronizando os grupos de acesso.

1. **Suba os containers:**
   ```bash
   # Com Docker:
   docker compose up -d --build

   # Ou com Podman:
   podman-compose up -d --build
   ```

2. **Crie a conta de Administrador inicial (Superusuário):**
   ```bash
   # Com Docker:
   docker compose exec web python manage.py createsuperuser

   # Ou com Podman:
   podman-compose exec web python manage.py createsuperuser
   ```

3. **Acesse no navegador:**
   - URL da aplicação: [http://127.0.0.1:8000/entrar/](http://127.0.0.1:8000/entrar/)
   - Painel Django Admin: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)

4. **Para parar os serviços:**
   ```bash
   docker compose down
   # ou: podman-compose down
   ```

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

## 🚀 Deploy em Produção (Render / Cloud)

O repositório já inclui configurações prontas para deploy simplificado na nuvem:

- **Render Blueprint (`render.yaml`)**:
  Provisiona automaticamente a aplicação Web em Python com servidor **Gunicorn** e a instância gerenciada do PostgreSQL.
- **Script de Build (`build.sh`)**:
  Executa a instalação de dependências, coleta de estáticos para o **WhiteNoise** e aplicação de migrações durante o deploy.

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

