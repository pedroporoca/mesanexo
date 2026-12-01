# Automação RPA / E2E com Playwright — MesaNexo

Este módulo contém a automação ponta a ponta (RPA/E2E) construída em **Python + Playwright** para validar automaticamente o ciclo operacional completo do MesaNexo em um navegador real (Chromium).

> **Separação de ambientes:** O Playwright fica isolado em `requirements-dev.txt` para manter a imagem Docker de produção (`requirements.txt`) leve e rápida.

---

## O que a automação executa

1. **Login (`/entrar/`):** Autentica o usuário na interface web.
2. **Cadastro de Produto (`/produtos/novo/`):** Cria um produto com nome único e aciona a busca automática de imagem via API REST no formulário.
3. **Cadastro e Abertura de Mesa (`/mesas/nova/` → `/mesas/`):** Cadastra uma mesa exclusiva da execução e clica em **Iniciar atendimento**.
4. **Lançamento de Item:** Abre o modal de cardápio (`#modal-add-item`), filtra pelo nome do produto, seleciona o card, define quantidade `2` e confirma.
5. **Pagamento com Calculadora de Troco:** Abre `#modal-add-payment`, seleciona `DINHEIRO`, informa `R$ 50,00` entregue, valida o cálculo automático de troco e liquida o saldo.
6. **Fechamento da Comanda:** Intercepta e aceita o diálogo nativo `confirm()` do navegador, fecha o pedido e valida o banner `"Pedido totalmente pago e fechado"`.
7. **Evidências:** Gera automaticamente um screenshot da tela final (ou do ponto de falha) e um relatório estruturado em JSON em `rpa/evidencias/`.

---

## Pré-requisitos

Com o ambiente virtual ativo e o servidor Django rodando localmente (`python manage.py runserver`):

```bash
pip install -r requirements-dev.txt
playwright install chromium
```

Certifique-se de ter um usuário com permissões de **Administrador** (ex.: superusuário criado com `python manage.py createsuperuser`).

---

## Como executar

### Modo Headless (rápido, sem abrir janela)

```bash
python rpa/automacao_fluxo_pedido.py --username admin --password SUA_SENHA
```

### Modo Visual (assistindo o robô operar passo a passo)

```bash
python rpa/automacao_fluxo_pedido.py --username admin --password SUA_SENHA --headed --slow-mo 500
```

### Usando variáveis de ambiente

```bash
export MESANEXO_URL="http://127.0.0.1:8000"
export MESANEXO_USER="admin"
export MESANEXO_PASSWORD="SUA_SENHA"
python rpa/automacao_fluxo_pedido.py --headed --slow-mo 400
```

---

## Evidências geradas

Ao final de cada execução, os arquivos são salvos em `rpa/evidencias/` (ignorado pelo Git):

* `sucesso_<timestamp>.png` ou `erro_<timestamp>.png` — captura de tela completa.
* `relatorio_<timestamp>.json` — resumo estruturado com URL do pedido, status, troco calculado e caminho do screenshot.
