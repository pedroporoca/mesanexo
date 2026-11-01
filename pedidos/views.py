from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    ColaboradorForm,
    EditarColaboradorForm,
    ItemPedidoForm,
    MesaForm,
    PagamentoForm,
    ProdutoForm,
    RedefinirSenhaColaboradorForm,
)
from .models import ItemPedido, Mesa, Pagamento, Pedido, Produto


@login_required
def inicio(request):
    return render(request, "pedidos/inicio.html")


# ==============================================================================
# MESAS
# ==============================================================================

@login_required
@permission_required("pedidos.view_mesa", raise_exception=True)
def mesas(request):
    pedidos_abertos = {
        pedido.mesa_id: pedido
        for pedido in Pedido.objects.filter(status=Pedido.Status.ABERTO)
    }

    # Identificar pedidos fechados com saldo pendente (aguardando pagamento)
    pedidos_aguardando = {}
    for pedido in (
        Pedido.objects.filter(status=Pedido.Status.FECHADO)
        .select_related("mesa")
        .order_by("-fechado_em")
    ):
        if pedido.mesa_id not in pedidos_abertos and pedido.mesa_id not in pedidos_aguardando:
            if pedido.saldo_pendente > Decimal("0.00"):
                pedidos_aguardando[pedido.mesa_id] = pedido

    linhas = []
    total_livres = 0
    total_ocupadas = 0
    total_aguardando = 0

    for mesa in Mesa.objects.order_by("numero"):
        ped_aberto = pedidos_abertos.get(mesa.pk)
        ped_aguardando = pedidos_aguardando.get(mesa.pk)

        if ped_aberto:
            status_mesa = "OCUPADA"
            pedido_mesa = ped_aberto
            total_ocupadas += 1
        elif ped_aguardando:
            status_mesa = "AGUARDANDO"
            pedido_mesa = ped_aguardando
            total_aguardando += 1
        else:
            status_mesa = "LIVRE"
            pedido_mesa = None
            total_livres += 1

        linhas.append({
            "mesa": mesa,
            "status": status_mesa,
            "pedido": pedido_mesa,
            "tem_pedidos": mesa.pedido_set.exists(),
        })

    return render(request, "pedidos/mesas.html", {
        "linhas": linhas,
        "total_mesas": len(linhas),
        "total_livres": total_livres,
        "total_ocupadas": total_ocupadas,
        "total_aguardando": total_aguardando,
    })


@login_required
@permission_required("pedidos.add_mesa", raise_exception=True)
def criar_mesa(request):
    form = MesaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        mesa = form.save()
        messages.success(request, f"Mesa {mesa.numero} cadastrada com sucesso.")
        return redirect("mesas")
    return render(request, "pedidos/formulario.html", {
        "titulo": "Nova mesa",
        "form": form,
        "voltar_url": "mesas",
    })


@login_required
@permission_required("pedidos.change_mesa", raise_exception=True)
def editar_mesa(request, mesa_id):
    mesa = get_object_or_404(Mesa, pk=mesa_id)
    form = MesaForm(request.POST or None, instance=mesa)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Mesa {mesa.numero} atualizada com sucesso.")
        return redirect("mesas")
    return render(request, "pedidos/formulario.html", {
        "titulo": f"Editar Mesa {mesa.numero}",
        "form": form,
        "voltar_url": "mesas",
    })


@login_required
@permission_required("pedidos.delete_mesa", raise_exception=True)
@require_POST
def excluir_mesa(request, mesa_id):
    mesa = get_object_or_404(Mesa, pk=mesa_id)
    if mesa.pedido_set.exists():
        messages.error(
            request,
            f"A Mesa {mesa.numero} possui histórico de pedidos e não pode ser excluída.",
        )
        return redirect("mesas")
    numero = mesa.numero
    mesa.delete()
    messages.success(request, f"Mesa {numero} excluída com sucesso.")
    return redirect("mesas")


# ==============================================================================
# PEDIDOS
# ==============================================================================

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

    fim = pedido.fechado_em or timezone.now()
    delta = fim - pedido.criado_em
    horas, resto = divmod(int(delta.total_seconds()), 3600)
    minutos, _ = divmod(resto, 60)
    if horas > 0:
        duracao = f"{horas}h {minutos}min"
    else:
        duracao = f"{minutos}min"

    produtos_disponiveis = Produto.objects.filter(ativo=True).order_by("nome")

    return render(request, "pedidos/detalhe.html", {
        "pedido": pedido,
        "itens": itens,
        "pagamentos": pagamentos,
        "duracao": duracao,
        "total": pedido.total,
        "pago": pedido.total_pago,
        "saldo": pedido.saldo_pendente,
        "item_form": ItemPedidoForm() if pedido.status == Pedido.Status.ABERTO else None,
        "pagamento_form": PagamentoForm(),
        "produtos_disponiveis": produtos_disponiveis,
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
    messages.success(request, "Item adicionado com sucesso.")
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


# ==============================================================================
# PRODUTOS
# ==============================================================================

@login_required
@permission_required("pedidos.view_produto", raise_exception=True)
def produtos(request):
    return render(request, "pedidos/produtos.html", {
        "produtos": Produto.objects.order_by("nome")
    })


@login_required
@permission_required("pedidos.add_produto", raise_exception=True)
def criar_produto(request):
    form = ProdutoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        produto = form.save()
        messages.success(request, f"Produto '{produto.nome}' cadastrado com sucesso.")
        return redirect("produtos")
    return render(request, "pedidos/formulario.html", {
        "titulo": "Novo produto",
        "form": form,
        "voltar_url": "produtos",
        "is_produto": True,
    })


@login_required
@permission_required("pedidos.change_produto", raise_exception=True)
def editar_produto(request, produto_id):
    produto = get_object_or_404(Produto, pk=produto_id)
    form = ProdutoForm(request.POST or None, request.FILES or None, instance=produto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Produto '{produto.nome}' atualizado com sucesso.")
        return redirect("produtos")
    return render(request, "pedidos/formulario.html", {
        "titulo": f"Editar {produto.nome}",
        "form": form,
        "voltar_url": "produtos",
        "is_produto": True,
        "produto": produto,
    })


@login_required
@permission_required("pedidos.change_produto", raise_exception=True)
@require_POST
def alternar_status_produto(request, produto_id):
    produto = get_object_or_404(Produto, pk=produto_id)
    produto.ativo = not produto.ativo
    produto.save(update_fields=["ativo"])
    status_str = "ativado e disponível para vendas" if produto.ativo else "desativado (inativo para novos pedidos)"
    messages.success(request, f"Produto '{produto.nome}' foi {status_str}.")
    return redirect("produtos")


@login_required
@permission_required("pedidos.delete_produto", raise_exception=True)
@require_POST
def excluir_produto(request, produto_id):
    produto = get_object_or_404(Produto, pk=produto_id)
    if produto.itempedido_set.exists():
        messages.error(
            request,
            f"O produto '{produto.nome}' já possui histórico de lançamentos. Desative-o em vez de excluir para preservar os dados contábeis.",
        )
        return redirect("produtos")
    nome = produto.nome
    produto.delete()
    messages.success(request, f"Produto '{nome}' excluído com sucesso.")
    return redirect("produtos")


# ==============================================================================
# USUÁRIOS
# ==============================================================================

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
        usuario = form.save()
        messages.success(request, f"Conta de {usuario.username} criada. Entregue a senha somente ao titular.")
        return redirect("usuarios")
    return render(request, "pedidos/formulario.html", {
        "titulo": "Novo colaborador",
        "form": form,
        "voltar_url": "usuarios",
    })


@login_required
@permission_required("auth.change_user", raise_exception=True)
def editar_usuario(request, user_id):
    usuario = get_object_or_404(User, pk=user_id)
    form = EditarColaboradorForm(request.POST or None, instance=usuario)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Dados do colaborador {usuario.username} atualizados.")
        return redirect("usuarios")
    return render(request, "pedidos/formulario.html", {
        "titulo": f"Editar {usuario.username}",
        "form": form,
        "voltar_url": "usuarios",
    })


@login_required
@permission_required("auth.change_user", raise_exception=True)
@require_POST
def alternar_status_usuario(request, user_id):
    usuario = get_object_or_404(User, pk=user_id)
    if usuario == request.user:
        messages.error(request, "Você não pode desativar sua própria conta de acesso.")
        return redirect("usuarios")
    usuario.is_active = not usuario.is_active
    usuario.save(update_fields=["is_active"])
    status_str = "ativada" if usuario.is_active else "desativada"
    messages.success(request, f"Conta do colaborador {usuario.username} foi {status_str}.")
    return redirect("usuarios")


@login_required
@permission_required("auth.change_user", raise_exception=True)
def redefinir_senha_usuario(request, user_id):
    usuario = get_object_or_404(User, pk=user_id)
    form = RedefinirSenhaColaboradorForm(user=usuario, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Senha de {usuario.username} redefinida com sucesso.")
        return redirect("usuarios")
    return render(request, "pedidos/formulario.html", {
        "titulo": f"Redefinir senha de {usuario.username}",
        "form": form,
        "voltar_url": "usuarios",
    })


# ==============================================================================
# RELATÓRIOS
# ==============================================================================

@login_required
@permission_required("pedidos.ver_relatorios", raise_exception=True)
def relatorio(request):
    hoje = timezone.localdate()
    pagamentos = (
        Pagamento.objects.filter(registrado_em__date=hoje)
        .select_related("pedido__mesa")
        .order_by("-registrado_em")
    )

    totais = {
        "DINHEIRO": Decimal("0.00"),
        "PIX": Decimal("0.00"),
        "DEBITO": Decimal("0.00"),
        "CREDITO": Decimal("0.00"),
    }
    for p in pagamentos:
        if p.forma in totais:
            totais[p.forma] += p.valor

    recebido = sum(totais.values(), Decimal("0.00"))

    dias_semana = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
    meses_ano = [
        "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
    ]
    data_extenso = f"{dias_semana[hoje.weekday()]}, {hoje.day} de {meses_ano[hoje.month - 1]} de {hoje.year}"

    por_forma = [
        {"nome": "Dinheiro", "total": totais["DINHEIRO"]},
        {"nome": "Pix", "total": totais["PIX"]},
        {"nome": "Cartão de débito", "total": totais["DEBITO"]},
        {"nome": "Cartão de crédito", "total": totais["CREDITO"]},
    ]

    return render(request, "pedidos/relatorio.html", {
        "data": hoje,
        "data_extenso": data_extenso,
        "recebido": recebido,
        "totais": totais,
        "por_forma": por_forma,
        "pagamentos": pagamentos,
    })
