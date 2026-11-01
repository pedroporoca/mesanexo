from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .api_views import BuscarImagensAPIView, ProdutoViewSet

router = DefaultRouter()
router.register("produtos", ProdutoViewSet, basename="api-produto")

urlpatterns = [
    # Rota direta para busca de imagens: /api/produtos/buscar-imagem/
    path("produtos/buscar-imagem/", BuscarImagensAPIView.as_view(), name="api-buscar-imagem"),
    path("produtos/buscar-imagens/", BuscarImagensAPIView.as_view(), name="api-buscar-imagens"),
    path("", include(router.urls)),
]
