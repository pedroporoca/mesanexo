"""
Módulo especializado de busca de imagens para o setor de bares e restaurantes.
Utiliza motor de busca com enriquecimento semântico gastronômico (focado em bebidas,
cervejas, drinks, porções e pratos comerciais), com múltiplos fallbacks resilientes.
"""

import json
import logging

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Acervo curado de alta resolução para fallback de emergência caso haja falta de conexão
FALLBACK_IMAGENS = {
    "cerveja": "https://images.unsplash.com/photo-1608270191961-a08083c27e85?auto=format&fit=crop&w=400&q=80",
    "chope": "https://images.unsplash.com/photo-1535958636474-b021ee887b13?auto=format&fit=crop&w=400&q=80",
    "caipirinha": "https://images.unsplash.com/photo-1551024709-8f23befc6f87?auto=format&fit=crop&w=400&q=80",
    "drink": "https://images.unsplash.com/photo-1514362545857-3bc16c4c7d1b?auto=format&fit=crop&w=400&q=80",
    "suco": "https://images.unsplash.com/photo-1613478223719-2ab802602423?auto=format&fit=crop&w=400&q=80",
    "refrigerante": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=400&q=80",
    "agua": "https://images.unsplash.com/photo-1548839140-29a749e1bc4e?auto=format&fit=crop&w=400&q=80",
    "batata": "https://images.unsplash.com/photo-1573080496219-bb080dd4f877?auto=format&fit=crop&w=400&q=80",
    "porcao": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=400&q=80",
    "petisco": "https://images.unsplash.com/photo-1541592106381-b31e9677c0e5?auto=format&fit=crop&w=400&q=80",
    "calabresa": "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=400&q=80",
    "frango": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=400&q=80",
    "hamburguer": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=400&q=80",
    "default": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=400&q=80",
}


# Palavras e domínios irrelevantes que devem ser estritamente descartados
PALAVRAS_IGNORADAS = [
    "canva", "vetor", "vector", "desenho", "artesanato", "clipart", "modelo de",
    "template", "silhouette", "silhueta", "coloring", "fantasia", "vestido", "roupa",
    "tatuagem", "tattoo", "adesivo", "quadro decorativo", "placa decorativa",
    "galinha", "frango vivo", "ave brahma", "estátua", "templo hindu", "deus brahma",
    "cardápio de", "cardapio de", "modelo cardápio", "fichas", "logo vetor",
]

DOMINIOS_IGNORADOS = [
    "canva.com", "elo7.com.br", "freepik.com", "shutterstock.com", "depositphotos.com",
]


def otimizar_consulta_gastronomica(termo: str) -> str:
    """
    Contextualiza o termo pesquisado com termos culinários e comerciais precisos,
    evitando homônimos irrelevantes (galinhas Brahma, divindades, pinturas, templates).
    """
    t = termo.strip().lower()

    # Cervejas e Chopes
    cervejas = [
        "heineken", "brahma", "skol", "antarctica", "amstel", "stella",
        "corona", "budweiser", "eisenbahn", "spaten", "original", "colorado",
        "becks", "beck's", "bohemia", "imperio", "império", "devassa",
        "chopp", "chope", "cerveja", "pilsen", "lager", "ipa", "malzbier", "weiss",
    ]
    if any(c in t for c in cervejas):
        return f"{termo.strip()} cerveja garrafa lata"

    # Destilados e doses
    destilados = [
        "vodka", "whisky", "whiskey", "gin", "rum", "tequila", "cachaça", "cachaca",
        "campari", "aperol", "licor", "conhaque", "sake", "sakê", "smirnoff", "absolut",
        "tanqueray", "red label", "black label", "jack daniels", "white horse",
        "51", "pitu", "pitú", "velho barreiro", "ypioca", "ypióca", "dose",
    ]
    if any(d in t for d in destilados):
        return f"{termo.strip()} garrafa dose bebida"

    # Drinks e coquetéis preparados
    drinks = [
        "caipirinha", "caipiroska", "mojito", "margarita", "aperol spritz",
        "pina colada", "piña colada", "cuba libre", "moscow mule", "martini",
        "coquetel", "batida", "drink",
    ]
    if any(dr in t for dr in drinks):
        return f"{termo.strip()} drink coquetel copo limão"

    # Vinhos e Espumantes
    vinhos = [
        "vinho", "espumante", "champagne", "prosecco", "sauvignon", "cabernet",
        "malbec", "merlot", "tinto", "branco", "rosé", "rose",
    ]
    if any(v in t for v in vinhos):
        return f"{termo.strip()} garrafa taça vinho"

    # Refrigerantes, Sucos e Não Alcoólicos
    nao_alcoolicos = [
        "coca-cola", "coca cola", "coca", "guaraná", "guarana", "pepsi", "fanta",
        "sprite", "schweppes", "soda", "tonica", "tônica", "h2oh", "refrigerante",
        "suco", "agua", "água", "mineral", "red bull", "monster", "energetico",
        "energético", "ice tea", "chá", "cha", "café", "cafe", "espresso",
    ]
    if any(na in t for na in nao_alcoolicos):
        return f"{termo.strip()} garrafa lata bebida"

    # Porções, Petiscos, Pratos e Lanches
    comidas = [
        "batata", "frita", "pastel", "coxinha", "mandioca", "macaxeira", "aipim",
        "frango", "calabresa", "torresmo", "picanha", "carne", "isca", "peixe",
        "camarão", "camarao", "petisco", "queijo", "provolone", "polenta", "kibe",
        "quibe", "tábua", "tabua", "frios", "espetinho", "espeto", "churrasco",
        "hamburguer", "burger", "sanduiche", "sanduíche", "lanche", "nachos",
        "bolinho", "tira-gosto", "salgado", "cebola", "aneis", "anéis",
    ]
    if any(co in t for co in comidas):
        return f"{termo.strip()} porção petisco comida foto"

    return f"{termo.strip()} foto comida bebida bar"


def _item_valido(titulo: str, url: str) -> bool:
    """Verifica se o resultado não contém ruídos, vetores, templates ou animais."""
    t_lower = titulo.lower()
    u_lower = url.lower()
    if any(ign in t_lower for ign in PALAVRAS_IGNORADAS):
        return False
    if any(dom in u_lower for dom in DOMINIOS_IGNORADOS):
        return False
    return True


def buscar_imagens_web(termo: str, limite: int = 6) -> list[dict]:
    """
    Pesquisa imagens reais de produtos e pratos na Web usando contextualização gastronômica
    e filtros rigorosos de qualidade. Retorna lista com thumbnails e URLs de alta qualidade.
    """
    query_otimizada = otimizar_consulta_gastronomica(termo)
    url = "https://www.bing.com/images/search"
    params = {
        "q": query_otimizada,
        "FORM": "HDRSC2",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
    }

    resultados = []
    try:
        response = requests.get(url, params=params, headers=headers, timeout=5)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        # Extrai blocos de metadados das imagens
        for elemento in soup.find_all(attrs={"m": True}):
            bloco = elemento.get("m")
            if not isinstance(bloco, str) or not bloco.strip().startswith("{"):
                continue
            try:
                dados = json.loads(bloco)
                if not isinstance(dados, dict):
                    continue
                thumb = dados.get("turl")
                full_url = dados.get("murl")
                # Limpa caracteres de formatação e highlights
                raw_title = dados.get("t") or dados.get("desc") or termo
                titulo = raw_title.replace("\ue000", "").replace("\ue001", "").strip()

                if thumb and full_url and full_url.startswith("http"):
                    if _item_valido(titulo, full_url):
                        resultados.append({
                            "title": titulo[:75],
                            "thumb": thumb,
                            "url": full_url,
                            "fonte": "Busca Comercial Web",
                        })

                if len(resultados) >= limite:
                    break
            except Exception:
                continue

    except requests.RequestException as exc:
        logger.warning("Falha na busca web para '%s': %s", termo, exc)
    except Exception as exc:
        logger.warning("Erro inesperado na busca web para '%s': %s", termo, exc)

    return resultados


def buscar_imagens_wikimedia(termo: str, limite: int = 6) -> list[dict]:
    """
    Mecanismo secundário via Wikimedia Commons (aplica filtro de imagens reais).
    """
    query = f"{termo} food drink beverage"
    params = {
        "action": "query",
        "generator": "search",
        "gsrnamespace": 6,
        "gsrsearch": query,
        "gsrlimit": min(limite * 2, 10),
        "prop": "imageinfo",
        "iiprop": "url",
        "iiurlwidth": 400,
        "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php"
    headers = {"User-Agent": "MesaNexo/1.0 (bar-management-app; contact@mesanexo.local)"}

    resultados = []
    extensoes = (".jpg", ".jpeg", ".png", ".webp")

    try:
        response = requests.get(url, params=params, headers=headers, timeout=4)
        response.raise_for_status()
        data = response.json()
        pages = data.get("query", {}).get("pages", {})

        for pagina in pages.values():
            titulo = pagina.get("title", "")
            if not any(titulo.lower().endswith(ext) for ext in extensoes):
                continue

            infos = pagina.get("imageinfo", [])
            if not infos:
                continue

            thumb = infos[0].get("thumburl") or infos[0].get("url")
            full_url = infos[0].get("url") or thumb

            if thumb:
                titulo_limpo = titulo.replace("File:", "").replace(".jpg", "").replace(".png", "")
                if _item_valido(titulo_limpo, full_url):
                    resultados.append({
                        "title": titulo_limpo[:75],
                        "thumb": thumb,
                        "url": full_url,
                        "fonte": "Wikimedia Commons",
                    })

            if len(resultados) >= limite:
                break

    except requests.RequestException as exc:
        logger.warning("Falha no fallback do Wikimedia Commons: %s", exc)
    except Exception as exc:
        logger.warning("Erro inesperado no Wikimedia Commons: %s", exc)

    return resultados


def buscar_imagens(query: str, limite: int = 6) -> list[dict]:
    """
    Função principal de pesquisa de imagens.
    Tenta o motor comercial contextualizado; caso vazio, aciona o Wikimedia Commons;
    caso sem conexão, aciona o acervo gastronômico curado.
    """
    termo = (query or "").strip()
    if not termo:
        return []

    # 1. Tenta motor gastronômico de alta precisão
    resultados = buscar_imagens_web(termo, limite=limite)

    # 2. Se não retornou nada, tenta Wikimedia com filtro
    if not resultados:
        resultados = buscar_imagens_wikimedia(termo, limite=limite)

    # 3. Se ainda vazio (ex: offline), aplica acervo curado
    if not resultados:
        fallback_url = obter_fallback_por_termo(termo)
        if fallback_url:
            resultados.append({
                "title": f"Sugestão para {termo}",
                "thumb": fallback_url,
                "url": fallback_url,
                "fonte": "Acervo Curado",
            })

    return resultados


def buscar_primeira_imagem(query: str) -> str | None:
    """Retorna a URL da foto mais relevante para o produto."""
    itens = buscar_imagens(query, limite=1)
    if itens:
        return itens[0].get("thumb") or itens[0].get("url")
    return None


def obter_fallback_por_termo(termo: str) -> str:
    """Mapeia palavras-chave para fotos gastronômicas de alta definição."""
    termo_lower = termo.lower()
    for chave, url in FALLBACK_IMAGENS.items():
        if chave in termo_lower:
            return url
    return FALLBACK_IMAGENS["default"]
