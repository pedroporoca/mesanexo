from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group, User

from .models import ItemPedido, Pagamento, Produto


class ProdutoForm(forms.ModelForm):
    class Meta:
        model = Produto
        fields = ("nome", "preco", "ativo")


class ItemPedidoForm(forms.ModelForm):
    class Meta:
        model = ItemPedido
        fields = ("produto", "quantidade")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["produto"].queryset = Produto.objects.filter(ativo=True)


class PagamentoForm(forms.ModelForm):
    class Meta:
        model = Pagamento
        fields = ("forma", "valor")


class ColaboradorForm(UserCreationForm):
    perfil = forms.ModelChoiceField(queryset=Group.objects.none(), label="Perfil")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["perfil"].queryset = Group.objects.filter(
            name__in=("Administrador", "Atendimento", "Caixa")
        ).order_by("name")

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.is_staff = False  # A interface própria não requer Django Admin.
        usuario.is_superuser = False
        if commit:
            usuario.save()
            usuario.groups.set([self.cleaned_data["perfil"]])
        return usuario
