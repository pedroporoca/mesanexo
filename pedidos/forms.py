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
    foto = forms.ImageField(
        required=False,
        label="Foto do produto (Upload manual)",
        help_text="Formatos suportados: PNG, JPG ou WEBP.",
        widget=forms.FileInput(attrs={"accept": "image/*", "id": "id_foto_manual", "class": "form-control-file"}),
    )
    foto_url = forms.URLField(
        required=False,
        label="Link direto da imagem (URL)",
        help_text="Pode ser preenchido manualmente ou selecionado via busca automática.",
        widget=forms.URLInput(attrs={"placeholder": "https://...", "id": "id_foto_url"}),
    )
    remover_foto = forms.BooleanField(
        required=False,
        label="Remover foto atual do produto",
        help_text="Marque para apagar a foto cadastrada.",
    )

    class Meta:
        model = Produto
        fields = ("nome", "preco", "ativo", "foto", "foto_url")
        labels = {
            "nome": "Nome do produto",
            "preco": "Preço (R$)",
            "ativo": "Disponível para venda (ativo)",
        }
        widgets = {
            "nome": forms.TextInput(attrs={"placeholder": "Ex: Cerveja Heineken 600ml", "id": "id_nome_produto"}),
            "preco": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00"}),
        }

    def save(self, commit=True):
        instance = super().save(commit=False)
        remover = self.cleaned_data.get("remover_foto")

        if remover:
            if instance.foto:
                instance.foto.delete(save=False)
            instance.foto = None
            instance.foto_url = None
        elif not instance.foto and not instance.foto_url and not instance.pk:
            # Ao cadastrar novo produto sem imagem, pesquisa automaticamente uma foto na web
            from .image_search import buscar_primeira_imagem
            sugestao = buscar_primeira_imagem(instance.nome)
            if sugestao:
                instance.foto_url = sugestao

        if commit:
            instance.save()
        return instance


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
