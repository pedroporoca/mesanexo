from decimal import Decimal
from django.contrib import admin
from .models import (
    EstacaoImpressao,
    ItemPedido,
    Mesa,
    Pagamento,
    Pedido,
    Produto,
    TrabalhoImpressao,
)
from django import forms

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
    def has_add_permission(self, request, obj=None):
        if obj is not None and obj.status == Pedido.Status.FECHADO:
            return False

        return super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.status == Pedido.Status.FECHADO:
            return False

        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.status == Pedido.Status.FECHADO:
            return False

        return super().has_delete_permission(request, obj)

class PagamentoAdminForm(forms.ModelForm):
    class Meta:
        model = Pagamento
        fields = ("forma", "valor")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Só bloqueia pagamentos que já existem em pedido fechado.
        if (
            self.instance.pk
            and self.instance.pedido.status == Pedido.Status.FECHADO
        ):
            self.fields["forma"].disabled = True
            self.fields["valor"].disabled = True
class PagamentoInline(admin.TabularInline):
    model = Pagamento
    extra = 1
    form = PagamentoAdminForm
    fields = ("forma", "valor", "registrado_em")
    readonly_fields = ("registrado_em",)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.status == Pedido.Status.FECHADO:
            return False

        return super().has_delete_permission(request, obj)

@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = (
        "id", "mesa", "status", "total_exibido",
        "valor_pago_exibido", "saldo_exibido", "criado_em","fechado_em",
    )
    readonly_fields = (
        "total_exibido", "valor_pago_exibido", "saldo_exibido", "fechado_em",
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

    
    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        if obj and obj.status == obj.Status.FECHADO:
            readonly_fields += (
                "mesa", "status", "criado_em",
            )
        return readonly_fields

    def has_delete_permission(self, request, obj=None):
        if obj and obj.status == obj.Status.FECHADO:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(EstacaoImpressao)
class EstacaoImpressaoAdmin(admin.ModelAdmin):
    list_display = ("nome", "ativa", "largura_colunas", "nome_impressora_local", "ultimo_contato")
    readonly_fields = ("ultimo_contato", "criado_em")


@admin.register(TrabalhoImpressao)
class TrabalhoImpressaoAdmin(admin.ModelAdmin):
    list_display = ("id", "tipo", "pedido", "estacao", "status", "solicitado_por", "tentativas", "criado_em")
    list_filter = ("status", "tipo", "estacao")
    readonly_fields = ("criado_em", "iniciado_em", "concluido_em")

