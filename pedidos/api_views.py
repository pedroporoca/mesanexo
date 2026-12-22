import secrets

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .image_search import buscar_imagens, buscar_primeira_imagem
from .impressao import reservar_proximo_trabalho
from .models import EstacaoImpressao, Produto, TrabalhoImpressao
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


def _extrair_token_impressao(request):
    token = (request.headers.get("X-Print-Token") or "").strip()
    if token:
        return token
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _autenticar_estacao_impressao(request):
    token_enviado = _extrair_token_impressao(request)
    if not token_enviado:
        return None
    estacao = EstacaoImpressao.objects.filter(token=token_enviado, ativa=True).first()
    if estacao is None:
        return None
    if not secrets.compare_digest(estacao.token, token_enviado):
        return None
    return estacao


def _atualizar_heartbeat_estacao(estacao, nome_impressora=""):
    campos = ["ultimo_contato"]
    estacao.ultimo_contato = timezone.now()
    nome_limpo = (nome_impressora or "").strip()[:150]
    if nome_limpo and nome_limpo != estacao.nome_impressora_local:
        estacao.nome_impressora_local = nome_limpo
        campos.append("nome_impressora_local")
    estacao.save(update_fields=campos)


class ProximoTrabalhoImpressaoAPIView(APIView):
    """
    Endpoint consumido pelo Agente de Impressão no notebook principal (Windows).
    Registra o heartbeat da estação e reserva atomicamente o próximo trabalho PENDENTE.
    """

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        estacao = _autenticar_estacao_impressao(request)
        if estacao is None:
            return Response(
                {"detail": "Token da estação de impressão inválido ou inativo."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        nome_impressora = (
            request.data.get("impressora")
            or request.headers.get("X-Printer-Name")
            or ""
        )
        _atualizar_heartbeat_estacao(estacao, nome_impressora=nome_impressora)

        trabalho = reservar_proximo_trabalho(estacao)
        estacao_info = {
            "id": estacao.pk,
            "nome": estacao.nome,
            "largura_colunas": estacao.largura_colunas,
        }
        if trabalho is None:
            return Response({"trabalho": None, "estacao": estacao_info})

        return Response(
            {
                "estacao": estacao_info,
                "trabalho": {
                    "id": trabalho.pk,
                    "tipo": trabalho.tipo,
                    "pedido_id": trabalho.pedido_id,
                    "reimpressao": trabalho.reimpressao,
                    "tentativas": trabalho.tentativas,
                    "criado_em": trabalho.criado_em.isoformat(),
                    "payload": trabalho.payload,
                },
            }
        )


class ConfirmarTrabalhoImpressaoAPIView(APIView):
    """
    Confirma ao servidor que o trabalho foi impresso com sucesso na impressora USB
    ou reporta a mensagem de erro para exibição no painel.
    """

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request, trabalho_id):
        estacao = _autenticar_estacao_impressao(request)
        if estacao is None:
            return Response(
                {"detail": "Token da estação de impressão inválido ou inativo."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        _atualizar_heartbeat_estacao(
            estacao,
            nome_impressora=request.data.get("impressora") or request.headers.get("X-Printer-Name") or "",
        )

        trabalho = get_object_or_404(TrabalhoImpressao, pk=trabalho_id, estacao=estacao)
        sucesso = request.data.get("sucesso", True)
        if isinstance(sucesso, str):
            sucesso = sucesso.lower() in ("true", "1", "sim", "yes")

        if sucesso:
            trabalho.status = TrabalhoImpressao.Status.IMPRESSO
            trabalho.erro_mensagem = ""
        else:
            trabalho.status = TrabalhoImpressao.Status.ERRO
            trabalho.erro_mensagem = str(request.data.get("erro") or "Falha desconhecida ao imprimir.")[:500]
        trabalho.concluido_em = timezone.now()
        trabalho.save(update_fields=["status", "erro_mensagem", "concluido_em"])

        return Response(
            {
                "id": trabalho.pk,
                "status": trabalho.status,
                "erro_mensagem": trabalho.erro_mensagem,
            }
        )


class StatusTrabalhoImpressaoAPIView(APIView):
    """
    Permite ao celular/navegador logado acompanhar em tempo real se a impressão
    enviada já saiu na impressora principal.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, trabalho_id):
        if not request.user.has_perm("pedidos.view_pedido"):
            return Response({"detail": "Sem permissão."}, status=status.HTTP_403_FORBIDDEN)

        trabalho = get_object_or_404(TrabalhoImpressao.objects.select_related("estacao"), pk=trabalho_id)
        return Response(
            {
                "id": trabalho.pk,
                "tipo": trabalho.tipo,
                "status": trabalho.status,
                "status_display": trabalho.get_status_display(),
                "erro_mensagem": trabalho.erro_mensagem,
                "estacao_online": bool(trabalho.estacao and trabalho.estacao.online),
                "impressora": trabalho.estacao.nome_impressora_local if trabalho.estacao else "",
            }
        )
