# 🖨️ Agente de Impressão Remota — MesaNexo (Windows + Elgin i7)

Este agente roda silenciosamente no **notebook principal (Windows)** conectado via USB na impressora térmica **Elgin i7**.

Ele busca automaticamente os pedidos de impressão enviados pelo celular dos funcionários no MesaNexo e imprime direto na Elgin i7 — **sem precisar configurar impressora em rede, IP fixo, compartilhamento do Windows ou confirmar janelas de impressão**.

---

## Pré-requisitos no Notebook Windows

1. **Driver oficial da Elgin i7 instalado** (a impressora aparece normalmente em *Configurações → Impressoras e scanners* do Windows).
2. **Python 3.10+** instalado no Windows (marque a opção **"Add Python to PATH"** durante a instalação).
   - **Não é necessário instalar nenhuma biblioteca com `pip`!** O agente usa apenas módulos nativos do Python e o spooler nativo do Windows (`winspool.drv`).

---

## Passo a Passo (Configuração Única)

### 1. Teste rápido da Elgin i7 (opcional)
Abra o Prompt de Comando (CMD) ou PowerShell dentro da pasta `agente_impressao` e execute:

```cmd
python agente.py --listar-impressoras
python agente.py --teste-local
```

Um cupom de teste deve sair imediatamente na Elgin i7.

### 2. Configure o `config.ini`
1. Acesse o MesaNexo como **Administrador** e clique em **Impressora** no menu lateral (`/impressao/`).
2. Clique em **📋 Copiar config.ini**.
3. Crie o arquivo `agente_impressao\config.ini` no notebook e cole o conteúdo copiado.

### 3. Teste conectado ao servidor
Execute `iniciar_agente.bat` (clique duas vezes).
- Você verá no terminal: `Agente de Impressão MesaNexo iniciado!` e `Impressora selecionada: ELGIN i7...`.
- Atualize a tela **Impressora** no MesaNexo: o status ficará **🟢 Agente Online**.
- Clique em **🖨️ Enviar Impressão de Teste** no sistema (ou teste pelo celular em qualquer pedido). O cupom sairá na hora!

### 4. Deixe rodando automático ao ligar o Windows (invisível e sem pedir permissão)
Depois de confirmar que o teste saiu certinho:
1. Feche a janela preta do `iniciar_agente.bat`.
2. Execute **`instalar_inicializacao_windows.bat`** (clique duas vezes).

Ele registra o `pythonw.exe` diretamente na inicialização do Windows (`HKCU\...\Run`), remove bloqueios de arquivos baixados e **não exibe nenhum aviso de segurança nem janela preta** quando o notebook ligar — ideal para operadores que não precisam mexer em nada no PC.

Para desinstalar a inicialização automática no futuro, execute **`remover_inicializacao_windows.bat`**.

---

## Solução Rápida de Problemas

- **Erro `SSL: CERTIFICATE_VERIFY_FAILED` no Windows?**
  - Instale os certificados atualizados com `pip install certifi` no notebook, ou adicione `verificar_ssl = false` na seção `[mesanexo]` do `config.ini`.
- **Acentos saíram estranhos na Elgin i7?**
  - No `config.ini`, troque `encoding = cp860` para `encoding = cp850` (ou `encoding = ascii` para imprimir sem acentos).
- **O cupom cortou muito perto da última linha na serrilha?**
  - Aumente `avanco_linhas = 5` para `6` ou `7` no `config.ini`.
- **O notebook tem mais de uma impressora instalada?**
  - Rode `python agente.py --listar-impressoras`, copie o nome exato da Elgin i7 e coloque em `nome = ...` no `config.ini`.
- **Onde vejo os logs se algo der errado?**
  - No arquivo `agente_impressao\agente_impressao.log`.
