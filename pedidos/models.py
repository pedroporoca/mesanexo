from datetime import timedelta
from decimal import Decimal
import secrets

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

class CategoriaProduto(models.Model):
    nome = models.CharField(max_length=60, unique=True, verbose_name="Nome da categoria")
    ordem = models.PositiveIntegerField(default=0, verbose_name="Ordem de exibição")

    class Meta:
        verbose_name = "Categoria de Produto"
        verbose_name_plural = "Categorias de Produtos"
        ordering = ["ordem", "nome"]

    def __str__(self):
        return self.nome


class Produto(models.Model):
    categoria = models.ForeignKey(
        CategoriaProduto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="produtos",
        verbose_name="Categoria",
    )
    nome = models.CharField(max_length=100)
    preco = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    ativo = models.BooleanField(default=True)
    estoque = models.IntegerField(default=100, verbose_name="Quantidade em estoque")
    controlar_estoque = models.BooleanField(default=True, verbose_name="Controlar estoque")
    foto = models.ImageField(upload_to="produtos/", blank=True, null=True, verbose_name="Foto do produto")
    foto_url = models.URLField(max_length=500, blank=True, null=True, verbose_name="URL da foto")

    def __str__(self):
        return self.nome

    @property
    def imagem_url(self):
        """Retorna a URL da imagem (arquivo enviado manualmente ou URL pesquisada)."""
        if self.foto:
            try:
                return self.foto.url
            except Exception:
                pass
        if self.foto_url:
            return self.foto_url
        return None


class Mesa(models.Model):
    numero = models.CharField(max_length=50, unique=True, verbose_name="Identificador / Nome da mesa")

    @property
    def nome_exibicao(self):
        val = str(self.numero).strip()
        if val.lower().startswith("mesa"):
            return val
        if val.isdigit():
            return f"Mesa {int(val):02d}"
        return val

    def __str__(self):
        return self.nome_exibicao

class Pedido(models.Model):
    class Status(models.TextChoices):
        ABERTO = "ABERTO", "Aberto"
        FECHADO = "FECHADO", "Fechado"

    mesa = models.ForeignKey(Mesa, on_delete=models.PROTECT)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ABERTO,
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    fechado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        permissions = [
            ("fechar_pedido", "Pode fechar pedidos"),
            ("ver_relatorios", "Pode consultar relatórios"),
        ]

    def save(self, *args, **kwargs):
        if self.status == self.Status.FECHADO and self.fechado_em is None:
            self.fechado_em = timezone.now()

            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"fechado_em"}

        super().save(*args, **kwargs)

    @property
    def total(self):
        if not self.pk:
            return Decimal(0.00)
        return sum((item.subtotal for item in self.itens.all()), Decimal("0.00"))
    
    def __str__(self):
        return f"Pedido {self.pk} - {self.mesa}"
    
    @property
    def total_pago(self):
        if not self.pk:
            return Decimal("0.00")
        return sum(
            (pagamento.valor for pagamento in self.pagamentos.all()), Decimal("0.00")
        )

    @property
    def valor_pago(self):
        return self.total_pago

    @property
    def saldo_pendente(self):
        return self.total - self.total_pago




class ItemPedido(models.Model):
    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    quantidade = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    preco_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        editable=False,
        default=0,
    )
    impresso = models.BooleanField(default=False, verbose_name="Impresso para cozinha/bar")
    criado_em = models.DateTimeField(default=timezone.now)

    def save(self, *args, **kwargs):
        if self._state.adding and not self.preco_unitario:
            self.preco_unitario = self.produto.preco
        super().save(*args, **kwargs)

    @property
    def subtotal(self):
        if self.quantidade is None or self.preco_unitario is None:
            return Decimal("0.00")
        return self.quantidade * self.preco_unitario
    
    def __str__(self):
        return f"{self.quantidade}x {self.produto.nome}"


class Pagamento(models.Model):
    class Forma(models.TextChoices):
        DINHEIRO = "DINHEIRO", "Dinheiro"
        PIX = "PIX", "Pix"
        DEBITO = "DEBITO", "Cartão de débito"
        CREDITO = "CREDITO", "Cartão de crédito"

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.PROTECT,
        related_name="pagamentos",
    )
    forma = models.CharField(max_length=10, choices=Forma.choices)
    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    registrado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_forma_display()} - R$ {self.valor}"


def gerar_token_estacao():
    return secrets.token_urlsafe(32)


class EstacaoImpressao(models.Model):
    class LarguraPapel(models.IntegerChoices):
        MM58 = 32, "58mm (32 colunas)"
        MM80 = 48, "80mm (48 colunas)"

    nome = models.CharField(
        max_length=80,
        default="Impressora Principal",
        verbose_name="Nome da estação",
    )
    token = models.CharField(
        max_length=64,
        unique=True,
        default=gerar_token_estacao,
        verbose_name="Token de autenticação",
    )
    ativa = models.BooleanField(default=True, verbose_name="Estação ativa")
    largura_colunas = models.PositiveSmallIntegerField(
        choices=LarguraPapel.choices,
        default=LarguraPapel.MM80,
        verbose_name="Largura do papel",
    )
    nome_impressora_local = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Impressora detectada no notebook",
    )
    ultimo_contato = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Último contato do agente",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Estação de Impressão"
        verbose_name_plural = "Estações de Impressão"
        ordering = ["id"]

    @property
    def online(self):
        if not self.ultimo_contato:
            return False
        return (timezone.now() - self.ultimo_contato) <= timedelta(seconds=30)

    def __str__(self):
        return self.nome


class TrabalhoImpressao(models.Model):
    class Tipo(models.TextChoices):
        COZINHA = "COZINHA", "Comanda Cozinha / Bar"
        CONTA = "CONTA", "Conferência de Conta"
        TESTE = "TESTE", "Teste de Impressão"

    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        IMPRIMINDO = "IMPRIMINDO", "Imprimindo"
        IMPRESSO = "IMPRESSO", "Impresso"
        ERRO = "ERRO", "Erro"

    estacao = models.ForeignKey(
        EstacaoImpressao,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trabalhos",
        verbose_name="Estação de impressão",
    )
    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="trabalhos_impressao",
        verbose_name="Pedido",
    )
    tipo = models.CharField(max_length=15, choices=Tipo.choices, verbose_name="Tipo")
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDENTE,
        db_index=True,
        verbose_name="Status",
    )
    solicitado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trabalhos_impressao",
        verbose_name="Solicitado por",
    )
    reimpressao = models.BooleanField(default=False, verbose_name="Segunda via / reimpressão")
    payload = models.JSONField(default=dict, verbose_name="Dados do cupom")
    tentativas = models.PositiveSmallIntegerField(default=0, verbose_name="Tentativas")
    erro_mensagem = models.TextField(blank=True, default="", verbose_name="Detalhes do erro")
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    iniciado_em = models.DateTimeField(null=True, blank=True)
    concluido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Trabalho de Impressão"
        verbose_name_plural = "Trabalhos de Impressão"
        ordering = ["-criado_em"]

    def __str__(self):
        alvo = f"Pedido #{self.pedido_id}" if self.pedido_id else "Teste"
        return f"#{self.pk} {self.get_tipo_display()} ({alvo}) - {self.get_status_display()}"



