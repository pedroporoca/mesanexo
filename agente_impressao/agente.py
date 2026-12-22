"""
Agente Silencioso de Impressão Remota — MesaNexo (Windows + Elgin i7 / ESC-POS)

Consome a fila de impressão do servidor MesaNexo via HTTPS (saída) e imprime
diretamente na impressora térmica conectada via USB no notebook Windows,
sem janela de diálogo e sem depender de impressora em rede local.

Zero dependências externas: usa apenas a biblioteca padrão do Python + winspool.drv.
"""

import argparse
import configparser
import ctypes
from ctypes import wintypes
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import ssl
import subprocess
import sys
import textwrap
import time
import unicodedata
import urllib.error
import urllib.request


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PADRAO = BASE_DIR / "config.ini"
LOG_PADRAO = BASE_DIR / "agente_impressao.log"

# Comandos ESC/POS padrão (compatíveis com Elgin i7, i8, i9, Bematech, Epson, Daruma)
ESC = b"\x1b"
GS = b"\x1d"
CMD_INIT = ESC + b"@"
CMD_ALIGN_LEFT = ESC + b"a\x00"
CMD_ALIGN_CENTER = ESC + b"a\x01"
CMD_ALIGN_RIGHT = ESC + b"a\x02"
CMD_BOLD_ON = ESC + b"E\x01"
CMD_BOLD_OFF = ESC + b"E\x00"
CMD_SIZE_NORMAL = GS + b"!\x00"
CMD_SIZE_DOUBLE_H = GS + b"!\x01"
CMD_SIZE_DOUBLE_WH = GS + b"!\x11"
CMD_CUT_PARTIAL = GS + b"V\x42\x03"

CODEPAGES_ESCPOS = {
    "cp860": ESC + b"t\x03",   # PC860 Português (padrão ideal na Elgin i7)
    "cp850": ESC + b"t\x02",   # PC850 Multilingual
    "cp1252": ESC + b"t\x10",  # Windows-1252
    "ascii": b"",              # Sem acentos (fallback universal)
}


def configurar_log(caminho_log=LOG_PADRAO, silencioso=False):
    logger = logging.getLogger("mesanexo.impressao")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formato = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    arquivo = RotatingFileHandler(
        caminho_log,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    arquivo.setFormatter(formato)
    logger.addHandler(arquivo)

    if not silencioso and sys.stdout is not None:
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(formato)
        logger.addHandler(console)

    return logger


def _garantir_instancia_unica():
    """
    No Windows, usa um Mutex nomeado para garantir que apenas uma cópia do agente
    fique rodando em segundo plano (evita instâncias duplicadas).
    """
    if sys.platform != "win32":
        return None
    ERROR_ALREADY_EXISTS = 183
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    mutex = kernel32.CreateMutexW(None, False, "Local\\MesaNexoAgenteImpressaoMutex")
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return False
    return mutex


NOME_REGISTRO_RUN = "MesaNexoAgenteImpressao"
CHAVE_REGISTRO_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _desbloquear_arquivos_zona(pasta):
    """Remove o atributo Zone.Identifier (arquivos baixados da internet) para evitar alertas do Windows."""
    if sys.platform != "win32":
        return
    for item in Path(pasta).iterdir():
        if not item.is_file():
            continue
        ads = f"{item}:Zone.Identifier"
        try:
            if os.path.exists(ads):
                os.remove(ads)
        except OSError:
            pass


def _remover_atalho_antigo_startup():
    """Remove o atalho .lnk antigo da pasta Inicializar (que chamava .vbs e disparava alerta de segurança)."""
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return
    atalho = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "MesaNexo-AgenteImpressao.lnk"
    try:
        if atalho.exists():
            atalho.unlink()
    except OSError:
        pass


def instalar_inicializacao_windows():
    """
    Registra o agente diretamente em HKCU\\...\\Run executando pythonw.exe (sem .vbs,
    sem janela preta e sem pedir permissão/UAC ao ligar o Windows).
    """
    if sys.platform != "win32":
        raise RuntimeError("A inicialização automática é suportada apenas no Windows.")

    import winreg

    if not CONFIG_PADRAO.exists():
        raise FileNotFoundError(
            f"Crie primeiro o arquivo {CONFIG_PADRAO} com servidor_url e token do painel MesaNexo."
        )

    _desbloquear_arquivos_zona(BASE_DIR)
    _remover_atalho_antigo_startup()

    py_dir = Path(sys.executable).resolve().parent
    pythonw = py_dir / "pythonw.exe"
    executavel = str(pythonw if pythonw.exists() else Path(sys.executable).resolve())
    script = str(Path(__file__).resolve())
    comando = f'"{executavel}" "{script}" --silencioso'

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_REGISTRO_RUN, 0, winreg.KEY_SET_VALUE) as chave:
        winreg.SetValueEx(chave, NOME_REGISTRO_RUN, 0, winreg.REG_SZ, comando)

    DETACHED_PROCESS = 0x00000008
    CREATE_NO_WINDOW = 0x08000000
    subprocess.Popen(
        [executavel, script, "--silencioso"],
        cwd=str(BASE_DIR),
        creationflags=DETACHED_PROCESS | CREATE_NO_WINDOW,
        close_fds=True,
    )
    return comando


def remover_inicializacao_windows():
    """Remove o registro de inicialização automática do Windows e eventual atalho antigo."""
    if sys.platform != "win32":
        raise RuntimeError("A remoção da inicialização automática é suportada apenas no Windows.")

    import winreg

    _remover_atalho_antigo_startup()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_REGISTRO_RUN, 0, winreg.KEY_SET_VALUE) as chave:
            winreg.DeleteValue(chave, NOME_REGISTRO_RUN)
    except FileNotFoundError:
        pass


# ==============================================================================
# INTEGRAÇÃO NATIVA COM WINDOWS PRINT SPOOLER (winspool.drv — RAW ESC/POS)
# ==============================================================================

PRINTER_ENUM_LOCAL = 0x00000002
PRINTER_ENUM_CONNECTIONS = 0x00000004


class DOC_INFO_1W(ctypes.Structure):
    _fields_ = [
        ("pDocName", wintypes.LPCWSTR),
        ("pOutputFile", wintypes.LPCWSTR),
        ("pDatatype", wintypes.LPCWSTR),
    ]


class PRINTER_INFO_4W(ctypes.Structure):
    _fields_ = [
        ("pPrinterName", wintypes.LPWSTR),
        ("pServerName", wintypes.LPWSTR),
        ("Attributes", wintypes.DWORD),
    ]


def _carregar_winspool():
    if sys.platform != "win32":
        raise RuntimeError("A impressão RAW nativa via winspool.drv exige Windows.")

    winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)

    winspool.OpenPrinterW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
    winspool.OpenPrinterW.restype = wintypes.BOOL

    winspool.StartDocPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(DOC_INFO_1W)]
    winspool.StartDocPrinterW.restype = wintypes.DWORD

    winspool.StartPagePrinter.argtypes = [wintypes.HANDLE]
    winspool.StartPagePrinter.restype = wintypes.BOOL

    winspool.WritePrinter.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    winspool.WritePrinter.restype = wintypes.BOOL

    winspool.EndPagePrinter.argtypes = [wintypes.HANDLE]
    winspool.EndPagePrinter.restype = wintypes.BOOL

    winspool.EndDocPrinter.argtypes = [wintypes.HANDLE]
    winspool.EndDocPrinter.restype = wintypes.BOOL

    winspool.ClosePrinter.argtypes = [wintypes.HANDLE]
    winspool.ClosePrinter.restype = wintypes.BOOL

    winspool.GetDefaultPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    winspool.GetDefaultPrinterW.restype = wintypes.BOOL

    winspool.EnumPrintersW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    winspool.EnumPrintersW.restype = wintypes.BOOL

    return winspool


def listar_impressoras_windows():
    """Retorna a lista de nomes de impressoras instaladas no Windows."""
    winspool = _carregar_winspool()
    flags = PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS
    needed = wintypes.DWORD(0)
    returned = wintypes.DWORD(0)

    winspool.EnumPrintersW(flags, None, 4, None, 0, ctypes.byref(needed), ctypes.byref(returned))
    if needed.value == 0:
        return []

    buffer = ctypes.create_string_buffer(needed.value)
    ok = winspool.EnumPrintersW(
        flags,
        None,
        4,
        buffer,
        needed.value,
        ctypes.byref(needed),
        ctypes.byref(returned),
    )
    if not ok:
        return []

    array_type = PRINTER_INFO_4W * returned.value
    infos = ctypes.cast(buffer, ctypes.POINTER(array_type)).contents
    return [info.pPrinterName for info in infos if info.pPrinterName]


def obter_impressora_padrao_windows():
    """Retorna o nome da impressora padrão configurada no Windows."""
    winspool = _carregar_winspool()
    tamanho = wintypes.DWORD(0)
    winspool.GetDefaultPrinterW(None, ctypes.byref(tamanho))
    if tamanho.value == 0:
        return ""
    buf = ctypes.create_unicode_buffer(tamanho.value)
    if winspool.GetDefaultPrinterW(buf, ctypes.byref(tamanho)):
        return buf.value
    return ""


def resolver_impressora(nome_config=""):
    """
    Seleciona a impressora Windows alvo:
    1. Se configurada no config.ini, procura correspondência exata ou parcial.
    2. Caso vazia, detecta automaticamente a Elgin i7 (ou qualquer Elgin instalada).
    3. Por fim, utiliza a impressora padrão do Windows.
    """
    instaladas = listar_impressoras_windows()
    nome_alvo = (nome_config or "").strip()

    if nome_alvo:
        for imp in instaladas:
            if imp.lower() == nome_alvo.lower():
                return imp
        for imp in instaladas:
            if nome_alvo.lower() in imp.lower():
                return imp
        return nome_alvo

    # Prioriza Elgin i7 automaticamente
    for imp in instaladas:
        low = imp.lower()
        if "elgin" in low and "i7" in low:
            return imp
    for imp in instaladas:
        if "elgin" in imp.lower():
            return imp

    padrao = obter_impressora_padrao_windows()
    if padrao:
        return padrao
    if instaladas:
        return instaladas[0]
    raise RuntimeError("Nenhuma impressora encontrada no Windows. Verifique a conexão USB da Elgin i7.")


def enviar_raw_windows(nome_impressora, dados_bytes, nome_doc="MesaNexo"):
    """Envia bytes ESC/POS diretamente para o spooler RAW da impressora Windows."""
    winspool = _carregar_winspool()
    handle = wintypes.HANDLE()

    if not winspool.OpenPrinterW(nome_impressora, ctypes.byref(handle), None):
        err = ctypes.get_last_error()
        raise RuntimeError(f"Não foi possível abrir a impressora '{nome_impressora}' (erro Win32 {err}).")

    try:
        doc_info = DOC_INFO_1W()
        doc_info.pDocName = nome_doc
        doc_info.pOutputFile = None
        doc_info.pDatatype = "RAW"

        job_id = winspool.StartDocPrinterW(handle, 1, ctypes.byref(doc_info))
        if job_id == 0:
            err = ctypes.get_last_error()
            raise RuntimeError(f"Falha ao iniciar documento na impressora '{nome_impressora}' (erro Win32 {err}).")

        try:
            if not winspool.StartPagePrinter(handle):
                err = ctypes.get_last_error()
                raise RuntimeError(f"Falha ao iniciar página na impressora (erro Win32 {err}).")
            try:
                escrito = wintypes.DWORD(0)
                if not winspool.WritePrinter(handle, dados_bytes, len(dados_bytes), ctypes.byref(escrito)):
                    err = ctypes.get_last_error()
                    raise RuntimeError(f"Falha ao enviar dados para a impressora (erro Win32 {err}).")
            finally:
                winspool.EndPagePrinter(handle)
        finally:
            winspool.EndDocPrinter(handle)
    finally:
        winspool.ClosePrinter(handle)


# ==============================================================================
# FORMATAÇÃO ESC/POS OTIMIZADA PARA ELGIN i7 (80mm / 48 COLUNAS)
# ==============================================================================

def _codificar_texto(texto, encoding="cp860"):
    enc = (encoding or "cp860").lower().strip()
    if enc == "ascii":
        normalizado = unicodedata.normalize("NFKD", str(texto))
        return normalizado.encode("ascii", "ignore")
    try:
        return str(texto).encode(enc, "replace")
    except LookupError:
        normalizado = unicodedata.normalize("NFKD", str(texto))
        return normalizado.encode("ascii", "ignore")


def _fmt_moeda(valor_str):
    try:
        num = float(str(valor_str).replace(",", "."))
    except (TypeError, ValueError):
        num = 0.0
    return f"R$ {num:.2f}".replace(".", ",")


def _linha_colunas(esquerda, direita, largura):
    esquerda = str(esquerda)
    direita = str(direita)
    espacos = largura - len(esquerda) - len(direita)
    if espacos >= 1:
        return f"{esquerda}{' ' * espacos}{direita}"
    max_esq = max(1, largura - len(direita) - 1)
    return f"{esquerda[:max_esq]} {direita}"


def gerar_escpos(payload, encoding="cp860", avanco_linhas=5, cortar_papel=False):
    """
    Constrói o buffer ESC/POS formatado com negrito e fonte dupla nos destaques
    (nome da mesa, itens de cozinha e total a pagar), pronto para Elgin i7 (80mm).
    """
    enc = (encoding or "cp860").lower().strip()
    largura = int(payload.get("largura_colunas") or 48)
    sep = "-" * largura
    sep_duplo = "=" * largura
    tipo = (payload.get("tipo") or "").upper()

    out = bytearray()
    out += CMD_INIT
    out += CODEPAGES_ESCPOS.get(enc, CODEPAGES_ESCPOS["cp860"])

    def write_line(texto="", alinhar=CMD_ALIGN_LEFT, bold=False, size=CMD_SIZE_NORMAL):
        out.extend(alinhar)
        out.extend(CMD_BOLD_ON if bold else CMD_BOLD_OFF)
        out.extend(size)
        out.extend(_codificar_texto(texto, enc))
        out.extend(b"\n")

    if tipo == "COZINHA":
        if payload.get("eh_reimpressao"):
            write_line("*** SEGUNDA VIA / REIMPRESSAO ***", CMD_ALIGN_CENTER, bold=True)
        else:
            write_line("PRODUCAO - COZINHA / BAR", CMD_ALIGN_CENTER, bold=True)

        write_line(str(payload.get("mesa", "")).upper(), CMD_ALIGN_CENTER, bold=True, size=CMD_SIZE_DOUBLE_WH)
        write_line(f"Pedido #{payload.get('pedido_id')} | {payload.get('data_hora', '')}", CMD_ALIGN_CENTER)
        write_line(f"Atendente: {payload.get('atendente', '')}", CMD_ALIGN_CENTER)
        write_line(sep_duplo)

        for item in payload.get("itens", []):
            prefixo = f"{item['quantidade']}x "
            nome = str(item["nome"]).upper()
            partes = textwrap.wrap(nome, width=max(12, largura - len(prefixo))) or [""]
            write_line(f"{prefixo}{partes[0]}", CMD_ALIGN_LEFT, bold=True, size=CMD_SIZE_DOUBLE_H)
            for extra in partes[1:]:
                write_line(f"{' ' * len(prefixo)}{extra}", CMD_ALIGN_LEFT, bold=True, size=CMD_SIZE_DOUBLE_H)

        write_line(sep)
        write_line("Ticket de Producao - MesaNexo", CMD_ALIGN_CENTER)

    elif tipo == "CONTA":
        write_line("CONFERENCIA DE MESA", CMD_ALIGN_CENTER, bold=True)
        write_line(str(payload.get("mesa", "")).upper(), CMD_ALIGN_CENTER, bold=True, size=CMD_SIZE_DOUBLE_WH)
        write_line(f"Pedido #{payload.get('pedido_id')} | {payload.get('data_hora', '')}", CMD_ALIGN_CENTER)
        write_line(
            f"Inicio: {payload.get('inicio', '')} ({payload.get('duracao', '')}) | Atend: {payload.get('atendente', '')}",
            CMD_ALIGN_CENTER,
        )
        write_line(sep)
        write_line(_linha_colunas("QTD ITEM", "SUBTOTAL", largura), CMD_ALIGN_LEFT, bold=True)
        write_line(sep)

        itens = payload.get("itens", [])
        if itens:
            for item in itens:
                esq = f"{item['quantidade']}x {item['nome']}"
                dir_val = _fmt_moeda(item.get("subtotal", "0"))
                write_line(_linha_colunas(esq, dir_val, largura))
        else:
            write_line("Nenhum item consumido.", CMD_ALIGN_CENTER)

        write_line(sep)
        write_line(
            _linha_colunas("TOTAL CONSUMIDO", _fmt_moeda(payload.get("total", "0")), largura),
            bold=True,
        )

        pagamentos = payload.get("pagamentos", [])
        if pagamentos:
            write_line("Pagamentos realizados:", bold=True)
            for pag in pagamentos:
                write_line(
                    _linha_colunas(
                        f"  {pag.get('hora', '')} {pag.get('forma', '')}",
                        _fmt_moeda(pag.get("valor", "0")),
                        largura,
                    )
                )
            write_line(
                _linha_colunas("TOTAL PAGO", f"- {_fmt_moeda(payload.get('total_pago', '0'))}", largura),
                bold=True,
            )

        write_line(sep_duplo)
        try:
            saldo_num = float(str(payload.get("saldo_pendente", "0")).replace(",", "."))
        except ValueError:
            saldo_num = 0.0

        if saldo_num > 0:
            write_line(
                _linha_colunas("A PAGAR", _fmt_moeda(saldo_num), largura),
                bold=True,
                size=CMD_SIZE_DOUBLE_H,
            )
        else:
            write_line(
                _linha_colunas("CONTA LIQUIDADA", "R$ 0,00", largura),
                bold=True,
                size=CMD_SIZE_DOUBLE_H,
            )

        write_line(sep_duplo)
        write_line("PIX | Dinheiro | Cartao", CMD_ALIGN_CENTER)
        write_line("Doc. auxiliar de conferencia - sem valor fiscal", CMD_ALIGN_CENTER)
        write_line("Obrigado pela preferencia!", CMD_ALIGN_CENTER, bold=True)

    elif tipo == "TESTE":
        write_line("MESANEXO", CMD_ALIGN_CENTER, bold=True, size=CMD_SIZE_DOUBLE_WH)
        write_line("TESTE DE IMPRESSAO REMOTA", CMD_ALIGN_CENTER, bold=True)
        write_line(sep_duplo)
        write_line(f"Estacao: {payload.get('estacao_nome', 'Impressora Principal')}")
        write_line(f"Data/Hora: {payload.get('data_hora', '')}")
        write_line(f"Solicitado por: {payload.get('atendente', '')}")
        write_line(f"Largura: {largura} colunas | Codificacao: {enc}")
        write_line("Acentos: acao, porcao, feijao, cafe, agua")
        write_line(sep)
        write_line("Elgin i7 pronta para receber pedidos!", CMD_ALIGN_CENTER, bold=True)
        write_line(sep_duplo)

    else:
        texto = payload.get("texto_formatado") or str(payload)
        for linha in texto.splitlines():
            write_line(linha)

    # Restaura estilo e avança o papel além da serrilha da Elgin i7
    out += CMD_SIZE_NORMAL + CMD_BOLD_OFF + CMD_ALIGN_LEFT
    linhas_avanco = max(1, int(avanco_linhas))
    out += b"\n" * linhas_avanco

    if cortar_papel:
        out += CMD_CUT_PARTIAL

    return bytes(out)


# ==============================================================================
# CLIENTE HTTP (APENAS STDLIB) E LOOP PRINCIPAL DO AGENTE
# ==============================================================================

def carregar_configuracao(caminho=CONFIG_PADRAO):
    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(
            f"Arquivo de configuração não encontrado: {caminho}\n"
            f"Copie config.ini.example para config.ini e preencha servidor_url e token."
        )

    cfg = configparser.ConfigParser()
    cfg.read(caminho, encoding="utf-8")

    servidor_url = cfg.get("mesanexo", "servidor_url", fallback="").strip().rstrip("/")
    token = cfg.get("mesanexo", "token", fallback="").strip()
    intervalo = cfg.getfloat("mesanexo", "intervalo_segundos", fallback=1.5)
    verificar_ssl = cfg.getboolean("mesanexo", "verificar_ssl", fallback=True)
    ca_bundle = cfg.get("mesanexo", "ca_bundle", fallback="").strip()

    nome_impressora = cfg.get("impressora", "nome", fallback="").strip()
    encoding = cfg.get("impressora", "encoding", fallback="cp860").strip().lower()
    avanco_linhas = cfg.getint("impressora", "avanco_linhas", fallback=5)
    cortar_papel = cfg.getboolean("impressora", "cortar_papel", fallback=False)

    if not servidor_url or not token:
        raise ValueError("Configure 'servidor_url' e 'token' na seção [mesanexo] do config.ini.")

    return {
        "servidor_url": servidor_url,
        "token": token,
        "intervalo": max(0.5, intervalo),
        "verificar_ssl": verificar_ssl,
        "ca_bundle": ca_bundle,
        "nome_impressora": nome_impressora,
        "encoding": encoding,
        "avanco_linhas": avanco_linhas,
        "cortar_papel": cortar_papel,
    }


def criar_contexto_ssl(verificar_ssl=True, ca_bundle=""):
    """
    Cria o contexto TLS para o agente no Windows:
    - Por padrão usa os certificados do Windows + certifi (se instalado).
    - Permite apontar um arquivo CA customizado em 'ca_bundle'.
    - Permite 'verificar_ssl = false' no config.ini caso o Windows/antivírus
      ou cadeia intermediária do servidor cause CERTIFICATE_VERIFY_FAILED.
    """
    if not verificar_ssl:
        return ssl._create_unverified_context()

    if ca_bundle:
        return ssl.create_default_context(cafile=ca_bundle)

    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(cafile=certifi.where())
    except Exception:
        pass
    return ctx


def _http_post_json(url, token, body_dict, timeout=10, ssl_context=None):
    dados = json.dumps(body_dict).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=dados,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Print-Token": token,
            "User-Agent": "MesaNexo-PrintAgent/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def executar_ciclo(config, nome_impressora, logger, ssl_context=None):
    """Consulta o servidor uma vez, imprime se houver trabalho e confirma o resultado."""
    if ssl_context is None:
        ssl_context = criar_contexto_ssl(
            verificar_ssl=config.get("verificar_ssl", True),
            ca_bundle=config.get("ca_bundle", ""),
        )

    url_proximo = f"{config['servidor_url']}/api/impressao/proximo/"
    resposta = _http_post_json(
        url_proximo,
        config["token"],
        {"impressora": nome_impressora},
        ssl_context=ssl_context,
    )

    trabalho = resposta.get("trabalho")
    if not trabalho:
        return False

    trabalho_id = trabalho["id"]
    payload = trabalho.get("payload") or {}
    tipo = trabalho.get("tipo", "CUPOM")
    logger.info("Recebido trabalho #%s (%s). Imprimindo em '%s'...", trabalho_id, tipo, nome_impressora)

    sucesso = False
    erro_msg = ""
    try:
        escpos_bytes = gerar_escpos(
            payload,
            encoding=config["encoding"],
            avanco_linhas=config["avanco_linhas"],
            cortar_papel=config["cortar_papel"],
        )
        enviar_raw_windows(nome_impressora, escpos_bytes, nome_doc=f"MesaNexo-{trabalho_id}")
        sucesso = True
        logger.info("Trabalho #%s impresso com sucesso!", trabalho_id)
    except Exception as exc:
        erro_msg = str(exc)
        logger.error("Erro ao imprimir trabalho #%s: %s", trabalho_id, erro_msg)

    url_confirmar = f"{config['servidor_url']}/api/impressao/{trabalho_id}/confirmar/"
    try:
        _http_post_json(
            url_confirmar,
            config["token"],
            {
                "sucesso": sucesso,
                "erro": erro_msg,
                "impressora": nome_impressora,
            },
            ssl_context=ssl_context,
        )
    except Exception as exc:
        logger.warning("Não foi possível confirmar trabalho #%s no servidor: %s", trabalho_id, exc)

    return True


def main():
    parser = argparse.ArgumentParser(description="Agente de Impressão Remota MesaNexo (Windows / Elgin i7)")
    parser.add_argument("--config", default=str(CONFIG_PADRAO), help="Caminho para o arquivo config.ini")
    parser.add_argument("--listar-impressoras", action="store_true", help="Lista impressoras instaladas no Windows")
    parser.add_argument("--teste-local", action="store_true", help="Imprime um cupom de teste local direto na USB")
    parser.add_argument("--uma-vez", action="store_true", help="Executa apenas 1 consulta ao servidor e encerra")
    parser.add_argument("--silencioso", action="store_true", help="Registra logs apenas em arquivo")
    parser.add_argument(
        "--instalar-windows",
        action="store_true",
        help="Registra inicialização silenciosa no Windows (sem avisos de segurança) e inicia o agente",
    )
    parser.add_argument(
        "--remover-windows",
        action="store_true",
        help="Remove a inicialização automática do Windows",
    )
    args = parser.parse_args()

    logger = configurar_log(silencioso=args.silencioso)

    if args.instalar_windows:
        comando = instalar_inicializacao_windows()
        print("[OK] Inicialização automática silenciosa instalada com sucesso!")
        print(f"     Comando registrado: {comando}")
        print("\nO agente já foi iniciado em segundo plano e iniciará sozinho ao ligar o Windows,")
        print("sem janela preta e sem pedir nenhuma permissão.")
        return

    if args.remover_windows:
        remover_inicializacao_windows()
        print("[OK] Inicialização automática removida do Windows.")
        return

    if args.listar_impressoras:
        instaladas = listar_impressoras_windows()
        padrao = obter_impressora_padrao_windows()
        print("Impressoras instaladas no Windows:")
        for imp in instaladas:
            marcador = " (PADRÃO)" if imp == padrao else ""
            print(f"  - {imp}{marcador}")
        try:
            escolhida = resolver_impressora("")
            print(f"\nDetecção automática escolherá: {escolhida}")
        except Exception as exc:
            print(f"\nAviso: {exc}")
        return

    if args.teste_local:
        nome_cfg = ""
        encoding = "cp860"
        avanco = 5
        cortar = False
        if Path(args.config).exists():
            try:
                cfg = carregar_configuracao(args.config)
                nome_cfg = cfg["nome_impressora"]
                encoding = cfg["encoding"]
                avanco = cfg["avanco_linhas"]
                cortar = cfg["cortar_papel"]
            except Exception:
                pass
        impressora = resolver_impressora(nome_cfg)
        payload = {
            "tipo": "TESTE",
            "largura_colunas": 48,
            "estacao_nome": f"Teste Local ({impressora})",
            "atendente": "Notebook Principal",
            "data_hora": time.strftime("%d/%m/%Y %H:%M:%S"),
        }
        dados = gerar_escpos(payload, encoding=encoding, avanco_linhas=avanco, cortar_papel=cortar)
        enviar_raw_windows(impressora, dados, nome_doc="MesaNexo-TesteLocal")
        print(f"Cupom de teste local enviado com sucesso para: {impressora}")
        return

    config = carregar_configuracao(args.config)
    impressora = resolver_impressora(config["nome_impressora"])

    mutex = None
    if not args.uma_vez:
        mutex = _garantir_instancia_unica()
        if mutex is False:
            logger.info("Já existe uma instância do Agente MesaNexo rodando em segundo plano. Encerrando duplicata.")
            return

    ssl_context = criar_contexto_ssl(
        verificar_ssl=config["verificar_ssl"],
        ca_bundle=config["ca_bundle"],
    )

    logger.info("====================================================")
    logger.info("Agente de Impressão MesaNexo iniciado!")
    logger.info("Servidor: %s", config["servidor_url"])
    logger.info("Impressora selecionada: %s", impressora)
    logger.info(
        "Intervalo de consulta: %.1fs | Encoding: %s | Verificar SSL: %s",
        config["intervalo"],
        config["encoding"],
        "sim" if config["verificar_ssl"] else "não",
    )
    logger.info("====================================================")

    if args.uma_vez:
        executar_ciclo(config, impressora, logger, ssl_context=ssl_context)
        return

    falhas_consecutivas = 0
    while True:
        try:
            imprimiu = executar_ciclo(config, impressora, logger, ssl_context=ssl_context)
            if falhas_consecutivas > 0:
                logger.info("Conexão com o servidor MesaNexo restabelecida!")
            falhas_consecutivas = 0
            # Se imprimiu um item, verifica imediatamente se já há outro na fila
            time.sleep(0.2 if imprimiu else config["intervalo"])
        except urllib.error.HTTPError as exc:
            falhas_consecutivas += 1
            if exc.code == 401:
                logger.error("Token inválido ou estação inativa (HTTP 401). Verifique o config.ini.")
                time.sleep(10)
            else:
                logger.warning("Erro HTTP %s ao consultar servidor.", exc.code)
                time.sleep(min(10, 2 * falhas_consecutivas))
        except Exception as exc:
            falhas_consecutivas += 1
            if falhas_consecutivas in (1, 5) or falhas_consecutivas % 20 == 0:
                logger.warning("Falha temporária de conexão (tentativa %s): %s", falhas_consecutivas, exc)
                if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                    logger.warning(
                        "Dica SSL Windows: execute 'pip install certifi' ou adicione 'verificar_ssl = false' "
                        "na seção [mesanexo] do config.ini."
                    )
            time.sleep(min(10, 2 * falhas_consecutivas))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAgente encerrado pelo usuário.")
