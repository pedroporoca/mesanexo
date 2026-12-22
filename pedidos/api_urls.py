from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .api_views import (
    BuscarImagensAPIView,
    ConfirmarTrabalhoImpressaoAPIView,
    ProdutoViewSet,
    ProximoTrabalhoImpressaoAPIView,
    StatusTrabalhoImpressaoAPIView,
)

router = DefaultRouter()
router.register("produtos", ProdutoViewSet, basename="api-produto")

urlpatterns = [
    # Rota direta para busca de imagens: /api/produtos/buscar-imagem/
    path("produtos/buscar-imagem/", BuscarImagensAPIView.as_view(), name="api-buscar-imagem"),
    path("produtos/buscar-imagens/", BuscarImagensAPIView.as_view(), name="api-buscar-imagens"),
    # Fila de impressão remota (Agente local no notebook principal)
    path("impressao/proximo/", ProximoTrabalhoImpressaoAPIView.as_view(), name="api-impressao-proximo"),
    path(
        "impressao/<int:trabalho_id>/confirmar/",
        ConfirmarTrabalhoImpressaoAPIView.as_view(),
        name="api-impressao-confirmar",
    ),
    path(
        "impressao/trabalhos/<int:trabalho_id>/status/",
        StatusTrabalhoImpressaoAPIView.as_view(),
        name="api-impressao-status",
    ),
    path("", include(router.urls)),
]
