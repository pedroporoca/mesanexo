from decimal import Decimal

from django.contrib import admin

from .models import ItemPedido, Mesa, Pagamento, Pedido, Produto


admin.site.register(Produto)
admin.site.register(Mesa)


class ItemPedidoInline(admin.TabularInline):
    model = ItemPedido
    extra = 1
    fields = ("produto", "quantidade", "preco_unitario", "subtotal_exibido")
    readonly_fields = ("preco_unitario", "subtotal_exibido")

    @admin.display(description="Subtotal")
    def subtotal_exibido(self, obj):
        if not obj.pk:
            return "—"
        return f"R$ {obj.subtotal:.2f}"


class PagamentoInline(admin.TabularInline):
    model = Pagamento
    extra = 1


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = (
        "id", "mesa", "status", "total_exibido",
        "valor_pago_exibido", "saldo_exibido", "criado_em",
    )
    readonly_fields = (
        "total_exibido", "valor_pago_exibido", "saldo_exibido",
    )
    inlines = (ItemPedidoInline, PagamentoInline)

    @admin.display(description="Total")
    def total_exibido(self, obj):
        return f"R$ {obj.total:.2f}" if obj and obj.pk else "—"

    @admin.display(description="Valor pago")
    def valor_pago_exibido(self, obj):
        return f"R$ {obj.valor_pago:.2f}" if obj and obj.pk else "—"

    @admin.display(description="Saldo")
    def saldo_exibido(self, obj):
        if not obj or not obj.pk:
            return "—"
        saldo = obj.total - obj.valor_pago
        return f"R$ {saldo:.2f}"