from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ColaboradorForm, ItemPedidoForm, PagamentoForm, ProdutoForm
from .models import Mesa, Pagamento, Pedido, Produto


@login_required
def inicio(request):
    return render(request, "pedidos/inicio.html")


@login_required
@permission_required("pedidos.view_mesa", raise_exception=True)
def mesas(request):
    pedidos_abertos = {
        pedido.mesa_id: pedido
        for pedido in Pedido.objects.filter(status=Pedido.Status.ABERTO)
    }
    linhas = [
        (mesa, pedidos_abertos.get(mesa.pk))
        for mesa in Mesa.objects.order_by("numero")
    ]
    return render(request, "pedidos/mesas.html", {"linhas": linhas})


@login_required
@permission_required("pedidos.add_pedido", raise_exception=True)
@require_POST
def abrir_pedido(request, mesa_id):
    # A trava na mesa serializa duas tentativas de abertura ao mesmo tempo no PostgreSQL.
    with transaction.atomic():
        mesa = get_object_or_404(Mesa.objects.select_for_update(), pk=mesa_id)
        pedido = Pedido.objects.filter(
            mesa=mesa, status=Pedido.Status.ABERTO
        ).first()
        if pedido is None:
            pedido = Pedido.objects.create(mesa=mesa)
            messages.success(request, f"Pedido aberto para a mesa {mesa.numero}.")
        else:
            messages.info(request, "Esta mesa já possui um pedido aberto.")
    return redirect("pedido_detalhe", pedido_id=pedido.pk)


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
def pedidos(request):
    lista = Pedido.objects.select_related("mesa").order_by("-criado_em")[:100]
    return render(request, "pedidos/lista.html", {"pedidos": lista})


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
def pedido_detalhe(request, pedido_id):
    pedido = get_object_or_404(Pedido.objects.select_related("mesa"), pk=pedido_id)
    itens = list(pedido.itens.select_related("produto"))
    pagamentos = list(pedido.pagamentos.order_by("registrado_em"))
    total = sum((item.subtotal for item in itens), Decimal("0.00"))
    pago = sum((pagamento.valor for pagamento in pagamentos), Decimal("0.00"))
    return render(request, "pedidos/detalhe.html", {
        "pedido": pedido,
        "itens": itens,
        "pagamentos": pagamentos,
        "total": total,
        "pago": pago,
        "saldo": total - pago,
        "item_form": ItemPedidoForm() if pedido.status == Pedido.Status.ABERTO else None,
        "pagamento_form": PagamentoForm(),
    })


@login_required
@permission_required("pedidos.add_itempedido", raise_exception=True)
@require_POST
def adicionar_item(request, pedido_id):
    form = ItemPedidoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Confira o produto e a quantidade informados.")
        return redirect("pedido_detalhe", pedido_id=pedido_id)

    with transaction.atomic():
        pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pedido_id)
        if pedido.status == Pedido.Status.FECHADO:
            messages.error(request, "Não é possível lançar itens em um pedido fechado.")
            return redirect("pedido_detalhe", pedido_id=pedido_id)
        item = form.save(commit=False)
        item.pedido = pedido
        item.save()
    messages.success(request, "Item adicionado.")
    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.add_pagamento", raise_exception=True)
@require_POST
def registrar_pagamento(request, pedido_id):
    form = PagamentoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Confira a forma e o valor do pagamento.")
        return redirect("pedido_detalhe", pedido_id=pedido_id)

    with transaction.atomic():
        pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pedido_id)
        pagamento = form.save(commit=False)
        pagamento.pedido = pedido
        pagamento.save()
    messages.success(request, "Pagamento registrado.")
    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.fechar_pedido", raise_exception=True)
@require_POST
def fechar_pedido(request, pedido_id):
    with transaction.atomic():
        pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pedido_id)
        if pedido.status == Pedido.Status.ABERTO:
            pedido.status = Pedido.Status.FECHADO
            pedido.save(update_fields=["status", "fechado_em"])
            messages.success(request, "Pedido fechado. Pagamentos posteriores continuam permitidos.")
    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.view_produto", raise_exception=True)
def produtos(request):
    return render(request, "pedidos/produtos.html", {
        "produtos": Produto.objects.order_by("nome")
    })


@login_required
@permission_required("pedidos.add_produto", raise_exception=True)
def criar_produto(request):
    form = ProdutoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Produto cadastrado.")
        return redirect("produtos")
    return render(request, "pedidos/formulario.html", {
        "titulo": "Novo produto", "form": form,
    })


@login_required
@permission_required("pedidos.change_produto", raise_exception=True)
def editar_produto(request, produto_id):
    produto = get_object_or_404(Produto, pk=produto_id)
    form = ProdutoForm(request.POST or None, instance=produto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Produto atualizado.")
        return redirect("produtos")
    return render(request, "pedidos/formulario.html", {
        "titulo": f"Editar {produto.nome}", "form": form,
    })


@login_required
@permission_required("auth.view_user", raise_exception=True)
def usuarios(request):
    return render(request, "pedidos/usuarios.html", {
        "usuarios": User.objects.prefetch_related("groups").order_by("username")
    })


@login_required
@permission_required("auth.add_user", raise_exception=True)
def criar_usuario(request):
    form = ColaboradorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Conta criada. Entregue a senha somente ao titular.")
        return redirect("usuarios")
    return render(request, "pedidos/formulario.html", {
        "titulo": "Novo colaborador", "form": form,
    })


@login_required
@permission_required("pedidos.ver_relatorios", raise_exception=True)
def relatorio(request):
    hoje = timezone.localdate()
    pagamentos = Pagamento.objects.filter(registrado_em__date=hoje)
    por_forma = pagamentos.values("forma").annotate(total=Sum("valor")).order_by("forma")
    nomes = dict(Pagamento.Forma.choices)
    valores_por_forma = [
        {"nome": nomes[linha["forma"]], "total": linha["total"]}
        for linha in por_forma
    ]
    recebido = pagamentos.aggregate(total=Sum("valor"))["total"] or Decimal("0.00")
    return render(request, "pedidos/relatorio.html", {
        "data": hoje, "recebido": recebido, "por_forma": valores_por_forma,
    })
