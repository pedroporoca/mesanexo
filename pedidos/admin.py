from django.contrib import admin
from .models import ItemPedido, Mesa, Pedido, Produto, Pagamento

# Register your models here.

admin.site.register(Produto)
admin.site.register(Mesa)

class ItemPedidoInline(admin.TabularInline):
    model = ItemPedido
    extra = 1
    readonly_fields = ("preco_unitario", "subtotal")
    
    @admin.display(description="Subtotal")
    def subtotal_exibido(self, obj):
        if not obj.pk:
            return "—"
        return obj.subtotal

class PagamentoInline(admin.TabularInline):
    model = Pagamento
    extra = 1


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ("id", "mesa", "status", "criado_em")
    readonly_fields= ("total",)
    inlines = (ItemPedidoInline, PagamentoInline)

    @admin.display(description="Total")
    def total_exibido(self, obj):
        if obj is None or not obj.pk:
            return "—"
        return obj.total

