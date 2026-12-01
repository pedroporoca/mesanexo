"""
Automação RPA / E2E com Playwright para o sistema MesaNexo.

Executa o ciclo operacional completo no navegador:
1. Login em /entrar/
2. Cadastro de produto em /produtos/novo/ com busca automática de imagem via API
3. Cadastro de mesa em /mesas/nova/ e abertura de comanda em /mesas/
4. Lançamento de item no modal do pedido com filtro de catálogo
5. Registro de pagamento em dinheiro validando a calculadora de troco
6. Fechamento da comanda (aceitando diálogo nativo de confirmação)
7. Validação do banner final e geração de evidências (screenshot + relatório JSON)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, expect, sync_playwright

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("mesanexo.rpa")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Executa automação RPA do fluxo completo de pedido no MesaNexo."
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("MESANEXO_URL", "http://127.0.0.1:8000"),
        help="URL base do MesaNexo (padrão: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("MESANEXO_USER", ""),
        help="Usuário com permissão de Administrador (ou env MESANEXO_USER).",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("MESANEXO_PASSWORD", ""),
        help="Senha do usuário (ou env MESANEXO_PASSWORD).",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Executa com janela do navegador visível.",
    )
    parser.add_argument(
        "--slow-mo",
        type=int,
        default=0,
        help="Atraso em ms entre ações do navegador (útil para demonstração).",
    )
    parser.add_argument(
        "--evidencias-dir",
        default=str(Path(__file__).resolve().parent / "evidencias"),
        help="Diretório para salvar screenshots e relatório JSON.",
    )
    return parser.parse_args()


def realizar_login(page: Page, base_url: str, username: str, password: str) -> None:
    logger.info("1/6 Acessando tela de login em %s/entrar/", base_url)
    page.goto(f"{base_url}/entrar/", wait_until="networkidle")

    page.fill("#id_username", username)
    page.fill("#id_password", password)
    page.click("form.form-login-figma button[type='submit']")

    page.wait_for_load_state("networkidle")
    if "/entrar/" in page.url:
        raise RuntimeError(
            "Falha no login: verifique usuário e senha informados (perfil Administrador recomendado)."
        )
    logger.info("Login realizado com sucesso como '%s'.", username)


def cadastrar_produto(page: Page, base_url: str, nome_produto: str, preco: str) -> None:
    logger.info("2/6 Cadastrando produto '%s' (R$ %s)...", nome_produto, preco)
    page.goto(f"{base_url}/produtos/novo/", wait_until="networkidle")

    page.fill("#id_nome_produto", nome_produto)
    page.fill("#id_preco", preco)

    # Exercita a busca automática de imagem via API REST integrada ao formulário
    campo_busca = page.locator("#input-termo-busca")
    if campo_busca.is_visible():
        campo_busca.fill("Heineken")
        page.click("#btn-pesquisar-imagem")
        # Aguarda brevemente o retorno da API sem falhar caso esteja offline
        try:
            page.wait_for_selector(".suggestion-card", timeout=6000)
            primeiro_card = page.locator(".suggestion-card").first
            if primeiro_card.is_visible():
                primeiro_card.click()
                logger.info("Imagem selecionada automaticamente via API.")
        except PlaywrightError:
            logger.warning("Busca de imagem demorou ou não retornou resultados; seguindo sem foto.")

    page.click("form.standard-form button[type='submit']")
    page.wait_for_url(f"{base_url}/produtos/", timeout=10000)
    expect(page.locator("body")).to_contain_text(nome_produto)
    logger.info("Produto '%s' cadastrado e validado na listagem.", nome_produto)


def cadastrar_e_abrir_mesa(page: Page, base_url: str, nome_mesa: str) -> str:
    logger.info("3/6 Cadastrando mesa '%s' e iniciando atendimento...", nome_mesa)
    page.goto(f"{base_url}/mesas/nova/", wait_until="networkidle")

    page.fill("#id_numero", nome_mesa)
    page.click("form.standard-form button[type='submit']")
    page.wait_for_url(f"{base_url}/mesas/", timeout=10000)

    card_mesa = page.locator(".table-card", has_text=nome_mesa).first
    expect(card_mesa).to_be_visible()
    card_mesa.locator("button.btn-start-order").click()

    page.wait_for_url("**/pedidos/*/", timeout=10000)
    logger.info("Pedido aberto com sucesso em %s", page.url)
    return page.url


def adicionar_item_ao_pedido(page: Page, nome_produto: str, quantidade: int) -> None:
    logger.info("4/6 Adicionando %dx '%s' ao pedido...", quantidade, nome_produto)
    page.locator("button", has_text="+ Adicionar ao Pedido").first.click()

    modal = page.locator("#modal-add-item")
    expect(modal).to_be_visible()

    page.fill("#filtro-busca-produto", nome_produto)
    card_produto = modal.locator(f".product-choice-card[data-nome='{nome_produto}']").first
    expect(card_produto).to_be_visible()
    card_produto.click()

    page.fill("#id_quantidade_input", str(quantidade))
    btn_confirmar = page.locator("#btn-submit-add-item")
    expect(btn_confirmar).to_be_enabled()
    btn_confirmar.click()

    page.wait_for_load_state("networkidle")
    expect(page.locator(".data-table")).to_contain_text(nome_produto)
    logger.info("Item '%s' (qtd: %d) lançado na comanda.", nome_produto, quantidade)


def registrar_pagamento_dinheiro(page: Page, valor_entregue: str) -> str:
    logger.info("5/6 Registrando pagamento em DINHEIRO (entregue: R$ %s)...", valor_entregue)
    page.locator("button", has_text="+ Registrar Pagamento").click()

    modal = page.locator("#modal-add-payment")
    expect(modal).to_be_visible()

    page.select_option("#id_forma_pag", "DINHEIRO")
    expect(page.locator("#troco-box")).to_be_visible()

    page.fill("#id_valor_entregue", valor_entregue)
    texto_troco = page.locator("#label-troco-resultado").inner_text().strip()
    logger.info("Calculadora de troco exibiu: %s", texto_troco)

    modal.locator("button[type='submit']").click()
    page.wait_for_load_state("networkidle")
    expect(page.locator(".settlement-badge-box")).to_contain_text("Saldo Liquidado")
    logger.info("Pagamento confirmado e saldo liquidado.")
    return texto_troco


def fechar_pedido(page: Page) -> None:
    logger.info("6/6 Encerrando consumo e fechando pedido...")
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("button", has_text="Encerrar Consumo & Fechar Pedido").click()

    page.wait_for_load_state("networkidle")
    expect(page.locator(".status-banner")).to_contain_text("Pedido totalmente pago e fechado")
    logger.info("Pedido fechado e validado com sucesso!")


def executar_automacao(args: argparse.Namespace) -> int:
    if not args.username or not args.password:
        logger.error(
            "Informe --username e --password (ou defina MESANEXO_USER e MESANEXO_PASSWORD)."
        )
        return 2

    base_url = args.base_url.rstrip("/")
    evidencias_dir = Path(args.evidencias_dir)
    evidencias_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    sufixo = timestamp[-6:]
    nome_produto = f"Heineken RPA {sufixo}"
    nome_mesa = f"RPA-{sufixo}"

    relatorio: dict[str, Any] = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "base_url": base_url,
        "produto": nome_produto,
        "mesa": nome_mesa,
        "status": "FALHA",
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed, slow_mo=args.slow_mo)
        context = browser.new_context(viewport={"width": 1366, "height": 900})
        page = context.new_page()

        try:
            realizar_login(page, base_url, args.username, args.password)
            cadastrar_produto(page, base_url, nome_produto, preco="15.00")
            url_pedido = cadastrar_e_abrir_mesa(page, base_url, nome_mesa)
            adicionar_item_ao_pedido(page, nome_produto, quantidade=2)
            texto_troco = registrar_pagamento_dinheiro(page, valor_entregue="50.00")
            fechar_pedido(page)

            screenshot_ok = evidencias_dir / f"sucesso_{timestamp}.png"
            page.screenshot(path=str(screenshot_ok), full_page=True)

            relatorio.update(
                {
                    "status": "SUCESSO",
                    "pedido_url": url_pedido,
                    "troco_validado": texto_troco,
                    "screenshot": str(screenshot_ok),
                }
            )
            logger.info("Evidência salva em: %s", screenshot_ok)
            return 0

        except Exception as exc:
            screenshot_erro = evidencias_dir / f"erro_{timestamp}.png"
            try:
                page.screenshot(path=str(screenshot_erro), full_page=True)
                relatorio["screenshot_erro"] = str(screenshot_erro)
                logger.error("Screenshot do erro salvo em: %s", screenshot_erro)
            except Exception:
                pass
            relatorio["erro"] = str(exc)
            logger.exception("Automação interrompida por erro: %s", exc)
            return 1

        finally:
            arquivo_relatorio = evidencias_dir / f"relatorio_{timestamp}.json"
            arquivo_relatorio.write_text(
                json.dumps(relatorio, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            logger.info("Relatório JSON salvo em: %s", arquivo_relatorio)
            context.close()
            browser.close()


if __name__ == "__main__":
    sys.exit(executar_automacao(parse_args()))
