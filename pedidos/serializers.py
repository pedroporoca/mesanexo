from rest_framework import serializers
from .models import CategoriaProduto, Produto
from .image_search import buscar_primeira_imagem


class CategoriaProdutoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaProduto
        fields = ["id", "nome", "ordem"]


class ProdutoSerializer(serializers.ModelSerializer):
    """Serializer para CRUD completo de produtos via REST API."""
    categoria_nome = serializers.ReadOnlyField(source="categoria.nome")
    imagem_url = serializers.ReadOnlyField()
    auto_buscar_imagem = serializers.BooleanField(
        write_only=True,
        required=False,
        default=True,
        help_text="Se True e nenhuma foto/foto_url for fornecida, busca automaticamente uma imagem na web."
    )

    class Meta:
        model = Produto
        fields = [
            "id",
            "categoria",
            "categoria_nome",
            "nome",
            "preco",
            "ativo",
            "foto",
            "foto_url",
            "imagem_url",
            "auto_buscar_imagem",
        ]

    def create(self, validated_data):
        auto_buscar = validated_data.pop("auto_buscar_imagem", True)
        foto = validated_data.get("foto")
        foto_url = validated_data.get("foto_url")

        # Se não enviou foto manualmente e auto_buscar está ativo, busca automaticamente na web
        if not foto and not foto_url and auto_buscar:
            nome = validated_data.get("nome", "")
            sugestao_url = buscar_primeira_imagem(nome)
            if sugestao_url:
                validated_data["foto_url"] = sugestao_url

        return super().create(validated_data)


class AlterarFotoSerializer(serializers.Serializer):
    """Serializer específico para a ação de alterar foto manualmente de um produto."""
    foto = serializers.ImageField(required=False, allow_null=True)
    foto_url = serializers.URLField(required=False, allow_null=True, allow_blank=True)
    remover_foto = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        foto = attrs.get("foto")
        foto_url = attrs.get("foto_url")
        remover = attrs.get("remover_foto")

        if not foto and not foto_url and not remover:
            raise serializers.ValidationError(
                "Envie um arquivo de imagem em 'foto', um link em 'foto_url' ou 'remover_foto=true'."
            )
        return attrs


class BuscaImagemItemSerializer(serializers.Serializer):
    """Representa uma sugestão de imagem retornada pela busca."""
    title = serializers.CharField()
    thumb = serializers.URLField()
    url = serializers.URLField()
    fonte = serializers.CharField()
