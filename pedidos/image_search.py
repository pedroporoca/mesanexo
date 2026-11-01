"""
Módulo de busca automática de imagens para produtos do bar/restaurante.
Utiliza a API pública do Wikimedia Commons (sem necessidade de chave de API)
com suporte a thumbnails otimizados e fallback resiliente.
"""

import json
import logging
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

# Imagens de fallback de alta qualidade com licença livre para itens comuns de bar/restaurante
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


def buscar_imagens(query: str, limite: int = 6) -> list[dict]:
    """
    Pesquisa imagens no Wikimedia Commons com base no termo informado.
    Retorna uma lista de dicionários contendo url, thumb e title.
    """
    termo = (query or "").strip()
    if not termo:
        return []

    params = {
        "action": "query",
        "generator": "search",
        "gsrnamespace": 6,
        "gsrsearch": termo,
        "gsrlimit": min(limite * 2, 12),
        "prop": "imageinfo",
        "iiprop": "url",
        "iiurlwidth": 400,
        "format": "json",
    }

    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "MesaNexo/1.0 (bar-management-app; contact@mesanexo.local)"},
    )

    resultados = []
    extensoes_permitidas = (".jpg", ".jpeg", ".png", ".webp")

    try:
        with urllib.request.urlopen(req, timeout=4) as response:
            data = json.loads(response.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})

            # Ordena por índice de relevância retornado pelo search
            paginas_ordenadas = sorted(
                pages.values(),
                key=lambda p: p.get("index", 999),
            )

            for pagina in paginas_ordenadas:
                titulo = pagina.get("title", "")
                if not any(titulo.lower().endswith(ext) for ext in extensoes_permitidas):
                    continue

                infos = pagina.get("imageinfo", [])
                if not infos:
                    continue

                info = infos[0]
                thumb = info.get("thumburl") or info.get("url")
                full_url = info.get("url") or thumb

                if thumb:
                    # Limpa prefixo 'File:' do título
                    titulo_limpo = titulo.replace("File:", "").replace(".jpg", "").replace(".png", "")
                    resultados.append({
                        "title": titulo_limpo,
                        "thumb": thumb,
                        "url": full_url,
                        "fonte": "Wikimedia Commons",
                    })

                if len(resultados) >= limite:
                    break

    except Exception as exc:
        logger.warning("Falha na consulta à API do Wikimedia Commons para '%s': %s", termo, exc)

    # Se a busca não retornar nada ou estiver offline, aplica fallback inteligente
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
    """
    Retorna a URL da imagem mais relevante para o termo especificado,
    ou None se nenhuma for encontrada.
    """
    itens = buscar_imagens(query, limite=1)
    if itens:
        return itens[0].get("thumb") or itens[0].get("url")
    return None


def obter_fallback_por_termo(termo: str) -> str:
    """Retorna uma imagem adequada pelo nome do produto."""
    termo_lower = termo.lower()
    for chave, url in FALLBACK_IMAGENS.items():
        if chave in termo_lower:
            return url
    return FALLBACK_IMAGENS["default"]
