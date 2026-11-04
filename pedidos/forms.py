from django import forms
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.contrib.auth.models import Group, User

from .models import CategoriaProduto, ItemPedido, Mesa, Pagamento, Produto


class CategoriaProdutoForm(forms.ModelForm):
    class Meta:
        model = CategoriaProduto
        fields = ("nome", "ordem")
        labels = {
            "nome": "Nome da categoria",
            "ordem": "Ordem de exibição",
        }
        widgets = {
            "nome": forms.TextInput(attrs={
                "placeholder": "Ex: Cervejas, Destilados, Petiscos, Sucos...",
                "required": "required",
            }),
            "ordem": forms.NumberInput(attrs={
                "placeholder": "0",
                "min": "0",
            }),
        }

    def clean_nome(self):
        nome = self.cleaned_data.get("nome")
        if not nome or not str(nome).strip():
            raise forms.ValidationError("Informe o nome da categoria.")
        return str(nome).strip()


class MesaForm(forms.ModelForm):
    class Meta:
        model = Mesa
        fields = ("numero",)
        labels = {
            "numero": "Identificador / Nome da mesa",
        }
        widgets = {
            "numero": forms.TextInput(attrs={
                "class": "campo-numero",
                "placeholder": "Ex: 1, 10, Balcão, Varanda 02, Deck VIP...",
                "required": "required",
            }),
        }

    def clean_numero(self):
        numero = self.cleaned_data.get("numero")
        if not numero or not str(numero).strip():
            raise forms.ValidationError("Informe o identificador ou nome da mesa.")
        return str(numero).strip()


class ProdutoForm(forms.ModelForm):
    estoque = forms.IntegerField(
        required=False,
        initial=100,
        min_value=0,
        label="Quantidade em estoque",
        widget=forms.NumberInput(attrs={"min": "0", "placeholder": "100"}),
    )
    controlar_estoque = forms.BooleanField(
        required=False,
        initial=True,
        label="Controlar estoque automaticamente?",
    )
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
        fields = ("categoria", "nome", "preco", "estoque", "controlar_estoque", "ativo", "foto", "foto_url")
        labels = {
            "categoria": "Categoria do produto",
            "nome": "Nome do produto",
            "preco": "Preço (R$)",
            "estoque": "Quantidade em estoque",
            "controlar_estoque": "Controlar estoque automaticamente?",
            "ativo": "Disponível para venda (ativo)",
        }
        widgets = {
            "categoria": forms.Select(attrs={"class": "form-control"}),
            "nome": forms.TextInput(attrs={"placeholder": "Ex: Cerveja Heineken 600ml", "id": "id_nome_produto"}),
            "preco": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00"}),
        }

    def clean_estoque(self):
        val = self.cleaned_data.get("estoque")
        return 100 if val is None else val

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
