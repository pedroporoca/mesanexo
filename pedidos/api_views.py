from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .image_search import buscar_imagens, buscar_primeira_imagem
from .models import Produto
from .serializers import (
    AlterarFotoSerializer,
    BuscaImagemItemSerializer,
    ProdutoSerializer,
)


class PermissaoProduto(permissions.BasePermission):
    """
    Permite leitura para usuários autenticados ou anônimos (conforme configurações do bar),
    mas exige permissões específicas do Django para criar, alterar ou excluir produtos.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not request.user or not request.user.is_authenticated:
            return False

        if request.method == "POST":
            return request.user.has_perm("pedidos.add_produto")
        if request.method in ("PUT", "PATCH"):
            return request.user.has_perm("pedidos.change_produto")
        if request.method == "DELETE":
            return request.user.has_perm("pedidos.delete_produto")
        return True


class ProdutoViewSet(viewsets.ModelViewSet):
    """
    ViewSet REST para gerenciamento completo de Produtos:
    - GET /api/produtos/ -> lista produtos
    - POST /api/produtos/ -> cria produto (com busca automática de foto opcional)
    - GET /api/produtos/{id}/ -> detalha produto
    - PUT/PATCH /api/produtos/{id}/ -> atualiza produto
    - DELETE /api/produtos/{id}/ -> remove produto
    - POST /api/produtos/{id}/alterar-foto/ -> altera ou remove foto manualmente
    - POST /api/produtos/{id}/buscar-foto-auto/ -> busca e aplica foto automaticamente
    """

    queryset = Produto.objects.all().order_by("nome")
    serializer_class = ProdutoSerializer
    permission_classes = [PermissaoProduto]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @action(detail=False, methods=["get", "post"], url_path="buscar-imagens")
    def buscar_imagens_acao(self, request):
        """Busca imagens candidatas para produtos via GET ou POST."""
        if request.method == "GET":
            termo = request.query_params.get("q") or request.query_params.get("query") or request.query_params.get("nome") or ""
            limite = int(request.query_params.get("limite", 6))
        else:
            termo = request.data.get("q") or request.data.get("query") or request.data.get("nome") or ""
            limite = int(request.data.get("limite", 6))

        resultados = buscar_imagens(termo, limite=limite)
        serializer = BuscaImagemItemSerializer(resultados, many=True)
        return Response({
            "termo": termo,
            "total": len(resultados),
            "resultados": serializer.data,
        })

    @action(detail=True, methods=["post"], url_path="alterar-foto")
    def alterar_foto(self, request, pk=None):
        """
        Endpoint dedicado para alterar a foto do produto manualmente:
        Aceita upload de arquivo em 'foto', URL em 'foto_url' ou 'remover_foto=true'.
        """
        produto = self.get_object()
        serializer = AlterarFotoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        foto = serializer.validated_data.get("foto")
        foto_url = serializer.validated_data.get("foto_url")
        remover = serializer.validated_data.get("remover_foto")

        if remover:
            if produto.foto:
                produto.foto.delete(save=False)
            produto.foto = None
            produto.foto_url = None
        elif foto:
            # Substitui arquivo
            if produto.foto:
                produto.foto.delete(save=False)
            produto.foto = foto
            produto.foto_url = None
        elif foto_url:
            produto.foto_url = foto_url

        produto.save()
        return Response(ProdutoSerializer(produto).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="buscar-foto-auto")
    def buscar_foto_auto(self, request, pk=None):
        """
        Aciona busca automática na web pelo nome do produto existente
        e atualiza sua foto com o melhor resultado encontrado.
        """
        produto = self.get_object()
        nova_url = buscar_primeira_imagem(produto.nome)
        if not nova_url:
            return Response(
                {"detail": "Nenhuma imagem encontrada para o nome deste produto."},
                status=status.HTTP_404_NOT_FOUND,
            )

        produto.foto_url = nova_url
        produto.save()
        return Response(ProdutoSerializer(produto).data, status=status.HTTP_200_OK)


class BuscarImagensAPIView(APIView):
    """
    API REST para pesquisar sugestões de fotos de produtos na web em tempo real.
    - GET /api/produtos/buscar-imagens/?q=Heineken
    - POST /api/produtos/buscar-imagens/ com body {"q": "Heineken"}
    """

    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get(self, request):
        termo = request.query_params.get("q") or request.query_params.get("query") or request.query_params.get("nome") or ""
        limite = int(request.query_params.get("limite", 6))
        resultados = buscar_imagens(termo, limite=limite)
        serializer = BuscaImagemItemSerializer(resultados, many=True)
        return Response({
            "termo": termo,
            "total": len(resultados),
            "resultados": serializer.data,
        })

    def post(self, request):
        termo = request.data.get("q") or request.data.get("query") or request.data.get("nome") or ""
        limite = int(request.data.get("limite", 6))
        resultados = buscar_imagens(termo, limite=limite)
        serializer = BuscaImagemItemSerializer(resultados, many=True)
        return Response({
            "termo": termo,
            "total": len(resultados),
            "resultados": serializer.data,
        })
