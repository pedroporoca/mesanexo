from django import forms
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.contrib.auth.models import Group, User

from .models import ItemPedido, Mesa, Pagamento, Produto


class MesaForm(forms.ModelForm):
    class Meta:
        model = Mesa
        fields = ("numero",)
        labels = {
            "numero": "Número da mesa",
        }
        widgets = {
            "numero": forms.NumberInput(attrs={
                "min": "1",
                "class": "campo-numero",
                "placeholder": "Ex: 1",
                "required": "required",
            }),
        }

    def clean_numero(self):
        numero = self.cleaned_data.get("numero")
        if numero is not None and numero <= 0:
            raise forms.ValidationError("O número da mesa deve ser maior que zero.")
        return numero


class ProdutoForm(forms.ModelForm):
    class Meta:
        model = Produto
        fields = ("nome", "preco", "ativo")
        labels = {
            "nome": "Nome do produto",
            "preco": "Preço (R$)",
            "ativo": "Disponível para venda (ativo)",
        }
        widgets = {
            "nome": forms.TextInput(attrs={"placeholder": "Ex: Suco de Laranja"}),
            "preco": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00"}),
        }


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


class EditarColaboradorForm(forms.ModelForm):
    perfil = forms.ModelChoiceField(
        queryset=Group.objects.none(),
        label="Perfil",
        required=True,
    )

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "is_active")
        labels = {
            "first_name": "Nome",
            "last_name": "Sobrenome",
            "email": "E-mail",
            "is_active": "Conta ativa",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["perfil"].queryset = Group.objects.filter(
            name__in=("Administrador", "Atendimento", "Caixa")
        ).order_by("name")
        if self.instance.pk:
            grupo_atual = self.instance.groups.first()
            if grupo_atual:
                self.fields["perfil"].initial = grupo_atual

    def save(self, commit=True):
        usuario = super().save(commit=commit)
        perfil = self.cleaned_data.get("perfil")
        if commit and perfil:
            usuario.groups.set([perfil])
        return usuario


class RedefinirSenhaColaboradorForm(SetPasswordForm):
    pass
