from django.db import models
from decimal import Decimal
from django.core.validators import MinValueValidator
from django.utils import timezone
# Create your models here.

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


