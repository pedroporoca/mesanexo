from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.db import models, transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    CategoriaProdutoForm,
    ColaboradorForm,
    EditarColaboradorForm,
    ItemPedidoForm,
    MesaForm,
    PagamentoForm,
    ProdutoForm,
    RedefinirSenhaColaboradorForm,
)
from .impressao import (
    enfileirar_impressao_conta,
    enfileirar_impressao_cozinha,
    enfileirar_impressao_teste,
    obter_estacao_principal,
)
from .models import (
    CategoriaProduto,
    EstacaoImpressao,
    ItemPedido,
    Mesa,
    Pagamento,
    Pedido,
    Produto,
    TrabalhoImpressao,
    gerar_token_estacao,
)


@login_required
def inicio(request):
    total_mesas = Mesa.objects.count()
    pedidos_abertos = Pedido.objects.filter(status=Pedido.Status.ABERTO).select_related("mesa")
    mesas_ocupadas_ids = set(pedidos_abertos.values_list("mesa_id", flat=True))
    qtd_mesas_ocupadas = len(mesas_ocupadas_ids)
    qtd_pedidos_abertos = pedidos_abertos.count()
    taxa_ocupacao = int((qtd_mesas_ocupadas / total_mesas * 100)) if total_mesas > 0 else 0

    is_admin = request.user.groups.filter(name="Administrador").exists() or request.user.is_superuser
    faturamento_hoje = Decimal("0.00")
    total_pagamento_pendente = Decimal("0.00")

    if is_admin:
        hoje = timezone.localdate()
        faturamento_hoje = (
            Pagamento.objects.filter(registrado_em__date=hoje)
            .aggregate(total=Sum("valor"))["total"]
            or Decimal("0.00")
        )
        # Calcula soma de todos os saldos pendentes de pedidos abertos ou fechados
        pedidos_candidatos = Pedido.objects.filter(status__in=[Pedido.Status.ABERTO, Pedido.Status.FECHADO])
        total_pagamento_pendente = sum(
            (p.saldo_pendente for p in pedidos_candidatos if p.saldo_pendente > Decimal("0.00")),
            Decimal("0.00"),
        )

    return render(request, "pedidos/inicio.html", {
        "total_mesas": total_mesas,
        "qtd_mesas_ocupadas": qtd_mesas_ocupadas,
        "qtd_pedidos_abertos": qtd_pedidos_abertos,
        "taxa_ocupacao": taxa_ocupacao,
        "is_admin": is_admin,
        "faturamento_hoje": faturamento_hoje,
        "total_pagamento_pendente": total_pagamento_pendente,
    })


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
    itens = list(pedido.itens.select_related("produto").order_by("criado_em"))
    pagamentos = list(pedido.pagamentos.order_by("registrado_em"))

    fim = pedido.fechado_em or timezone.now()
    delta = fim - pedido.criado_em
    horas, resto = divmod(int(delta.total_seconds()), 3600)
    minutos, _ = divmod(resto, 60)
    if horas > 0:
        duracao = f"{horas}h {minutos}min"
    else:
        duracao = f"{minutos}min"

    produtos_disponiveis = Produto.objects.filter(ativo=True).select_related("categoria").order_by("nome")
    categorias = CategoriaProduto.objects.prefetch_related(
        models.Prefetch("produtos", queryset=Produto.objects.filter(ativo=True).order_by("nome"))
    ).order_by("ordem", "nome")
    produtos_sem_categoria = Produto.objects.filter(ativo=True, categoria__isnull=True).order_by("nome")

    novos_itens_count = sum(1 for item in itens if not item.impresso)
    estacao_impressao = obter_estacao_principal()

    return render(request, "pedidos/detalhe.html", {
        "pedido": pedido,
        "itens": itens,
        "pagamentos": pagamentos,
        "duracao": duracao,
        "total": pedido.total,
        "pago": pedido.total_pago,
        "saldo": pedido.saldo_pendente,
        "novos_itens_count": novos_itens_count,
        "estacao_impressao": estacao_impressao,
        "item_form": ItemPedidoForm() if pedido.status == Pedido.Status.ABERTO else None,
        "pagamento_form": PagamentoForm(),
        "produtos_disponiveis": produtos_disponiveis,
        "categorias": categorias,
        "produtos_sem_categoria": produtos_sem_categoria,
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
        produto = get_object_or_404(Produto.objects.select_for_update(), pk=item.produto_id)

        # Validação e baixa automática de estoque
        if produto.controlar_estoque and produto.estoque < item.quantidade:
            messages.error(
                request,
                f"Estoque insuficiente de '{produto.nome}'. Disponível: {produto.estoque}.",
            )
            return redirect("pedido_detalhe", pedido_id=pedido_id)

        item.pedido = pedido
        item.impresso = False
        item.save()

        if produto.controlar_estoque:
            produto.estoque -= item.quantidade
            produto.save(update_fields=["estoque"])

    messages.success(request, f"{item.quantidade}x '{produto.nome}' adicionado(s) com sucesso.")
    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.delete_itempedido", raise_exception=True)
@require_POST
def remover_item(request, pedido_id, item_id):
    with transaction.atomic():
        item = get_object_or_404(
            ItemPedido.objects.select_for_update().select_related("pedido", "produto"),
            pk=item_id,
            pedido_id=pedido_id,
        )
        if item.pedido.status == Pedido.Status.FECHADO:
            messages.error(request, "Não é possível remover itens de um pedido fechado.")
            return redirect("pedido_detalhe", pedido_id=pedido_id)

        produto = item.produto
        qtd = item.quantidade

        # Devolve o item cancelado/removido ao estoque
        if produto.controlar_estoque:
            produto.estoque += qtd
            produto.save(update_fields=["estoque"])

        item.delete()
        messages.success(request, f"Item '{produto.nome}' ({qtd}x) removido do pedido e estornado ao estoque.")

    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.change_itempedido", raise_exception=True)
@require_POST
def alterar_quantidade_item(request, pedido_id, item_id):
    with transaction.atomic():
        item = get_object_or_404(
            ItemPedido.objects.select_for_update().select_related("pedido", "produto"),
            pk=item_id,
            pedido_id=pedido_id,
        )
        if item.pedido.status == Pedido.Status.FECHADO:
            messages.error(request, "Não é possível alterar itens de um pedido fechado.")
            return redirect("pedido_detalhe", pedido_id=pedido_id)

        delta = request.POST.get("delta")
        if delta is not None:
            nova_qtd = item.quantidade + int(delta)
        else:
            nova_qtd = int(request.POST.get("quantidade", item.quantidade))

        if nova_qtd <= 0:
            if item.produto.controlar_estoque:
                item.produto.estoque += item.quantidade
                item.produto.save(update_fields=["estoque"])
            nome_p = item.produto.nome
            item.delete()
            messages.success(request, f"Item '{nome_p}' removido do pedido e retornado ao estoque.")
            return redirect("pedido_detalhe", pedido_id=pedido_id)

        produto = item.produto
        if nova_qtd > item.quantidade:
            diferenca = nova_qtd - item.quantidade
            if produto.controlar_estoque and produto.estoque < diferenca:
                messages.error(
                    request,
                    f"Estoque insuficiente de '{produto.nome}' para adicionar mais {diferenca}. Disponível: {produto.estoque}.",
                )
                return redirect("pedido_detalhe", pedido_id=pedido_id)
            if produto.controlar_estoque:
                produto.estoque -= diferenca
                produto.save(update_fields=["estoque"])
            item.quantidade = nova_qtd
            item.impresso = False  # O item adicional precisa ser impresso para a cozinha
            item.save(update_fields=["quantidade", "impresso"])
        elif nova_qtd < item.quantidade:
            diferenca = item.quantidade - nova_qtd
            if produto.controlar_estoque:
                produto.estoque += diferenca
                produto.save(update_fields=["estoque"])
            item.quantidade = nova_qtd
            item.save(update_fields=["quantidade"])

        messages.success(request, f"Quantidade de '{produto.nome}' alterada para {nova_qtd}.")

    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
def imprimir_cozinha(request, pedido_id):
    """
    Imprime os itens da comanda para a cozinha/bar.
    Por padrão imprime apenas os itens que acabaram de sair (novos/não impressos),
    ou reimprime a comanda completa com ?todos=1.
    """
    pedido = get_object_or_404(Pedido.objects.select_related("mesa"), pk=pedido_id)
    reimprimir_tudo = request.GET.get("todos") == "1"

    if reimprimir_tudo:
        itens_comanda = list(pedido.itens.select_related("produto").order_by("criado_em"))
        eh_reimpressao = True
    else:
        # Apenas os novos itens que saíram e ainda não foram impressos
        itens_comanda = list(pedido.itens.filter(impresso=False).select_related("produto").order_by("criado_em"))
        eh_reimpressao = False
        # Marca os novos itens como impressos
        pedido.itens.filter(impresso=False).update(impresso=True)

    return render(request, "pedidos/comanda_cozinha.html", {
        "pedido": pedido,
        "itens": itens_comanda,
        "eh_reimpressao": eh_reimpressao,
        "agora": timezone.now(),
    })


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
def imprimir_conta(request, pedido_id):
    """
    Imprime a prévia da conta/conferência da mesa para o cliente,
    com todos os itens consumidos, pagamentos e saldo a liquidar.
    """
    pedido = get_object_or_404(Pedido.objects.select_related("mesa"), pk=pedido_id)
    itens = list(pedido.itens.select_related("produto").order_by("criado_em"))
    pagamentos = list(pedido.pagamentos.order_by("registrado_em"))

    fim = pedido.fechado_em or timezone.now()
    delta = fim - pedido.criado_em
    horas, resto = divmod(int(delta.total_seconds()), 3600)
    minutos, _ = divmod(resto, 60)
    duracao = f"{horas}h {minutos}min" if horas > 0 else f"{minutos}min"

    return render(request, "pedidos/comprovante_conta.html", {
        "pedido": pedido,
        "itens": itens,
        "pagamentos": pagamentos,
        "duracao": duracao,
        "agora": timezone.now(),
    })


def _quer_json(request):
    accept = request.headers.get("Accept", "")
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in accept
    )


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
@require_POST
def enfileirar_cozinha(request, pedido_id):
    """Enfileira a comanda da cozinha/bar para impressão direta na impressora do notebook principal."""
    get_object_or_404(Pedido, pk=pedido_id)
    todos = request.POST.get("todos") in ("1", "true", "True", "sim")
    trabalho, motivo_vazio = enfileirar_impressao_cozinha(
        pedido_id=pedido_id,
        usuario=request.user,
        todos=todos,
    )

    if trabalho is None:
        if _quer_json(request):
            return JsonResponse({"ok": False, "mensagem": motivo_vazio}, status=400)
        messages.warning(request, motivo_vazio)
        return redirect("pedido_detalhe", pedido_id=pedido_id)

    estacao_online = bool(trabalho.estacao and trabalho.estacao.online)
    if estacao_online:
        msg = "Comanda enviada para a impressora principal!"
    else:
        msg = "Comanda colocada na fila (aguardando o notebook principal conectar)."

    if _quer_json(request):
        return JsonResponse(
            {
                "ok": True,
                "trabalho_id": trabalho.pk,
                "mensagem": msg,
                "estacao_online": estacao_online,
                "reimpressao": trabalho.reimpressao,
            }
        )

    messages.success(request, msg)
    return redirect("pedido_detalhe", pedido_id=pedido_id)


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
@require_POST
def enfileirar_conta(request, pedido_id):
    """Enfileira a conferência de conta para impressão direta na impressora do notebook principal."""
    get_object_or_404(Pedido, pk=pedido_id)
    trabalho = enfileirar_impressao_conta(pedido_id=pedido_id, usuario=request.user)
    estacao_online = bool(trabalho.estacao and trabalho.estacao.online)

    if estacao_online:
        msg = "Conta enviada para a impressora principal!"
    else:
        msg = "Conta colocada na fila (aguardando o notebook principal conectar)."

    if _quer_json(request):
        return JsonResponse(
            {
                "ok": True,
                "trabalho_id": trabalho.pk,
                "mensagem": msg,
                "estacao_online": estacao_online,
            }
        )

    messages.success(request, msg)
    return redirect("pedido_detalhe", pedido_id=pedido_id)


# ==============================================================================
# IMPRESSORA REMOTA & FILA DE IMPRESSÃO
# ==============================================================================

@login_required
@permission_required("pedidos.change_estacaoimpressao", raise_exception=True)
def painel_impressao(request):
    estacao = obter_estacao_principal()
    trabalhos = (
        TrabalhoImpressao.objects.filter(estacao=estacao)
        .select_related("pedido__mesa", "solicitado_por")
        .order_by("-criado_em")[:30]
    )
    servidor_base = request.build_absolute_uri("/").rstrip("/")
    return render(
        request,
        "pedidos/impressao.html",
        {
            "estacao": estacao,
            "trabalhos": trabalhos,
            "servidor_base": servidor_base,
            "larguras": EstacaoImpressao.LarguraPapel.choices,
        },
    )


@login_required
@permission_required("pedidos.change_estacaoimpressao", raise_exception=True)
@require_POST
def configurar_estacao_impressao(request):
    estacao = obter_estacao_principal()
    nome = (request.POST.get("nome") or "").strip()
    largura_raw = request.POST.get("largura_colunas")
    ativa = request.POST.get("ativa") in ("on", "true", "1", "True")

    if nome:
        estacao.nome = nome[:80]
    if largura_raw in ("32", "48"):
        estacao.largura_colunas = int(largura_raw)
    estacao.ativa = ativa
    estacao.save(update_fields=["nome", "largura_colunas", "ativa"])
    messages.success(request, "Configurações da estação de impressão atualizadas.")
    return redirect("painel_impressao")


@login_required
@permission_required("pedidos.change_estacaoimpressao", raise_exception=True)
@require_POST
def regenerar_token_estacao(request):
    estacao = obter_estacao_principal()
    estacao.token = gerar_token_estacao()
    estacao.save(update_fields=["token"])
    messages.success(
        request,
        "Novo token gerado. Atualize o arquivo config.ini no agente do notebook principal.",
    )
    return redirect("painel_impressao")


@login_required
@permission_required("pedidos.change_estacaoimpressao", raise_exception=True)
@require_POST
def testar_impressao(request):
    estacao = obter_estacao_principal()
    enfileirar_impressao_teste(estacao, request.user)
    if estacao.online:
        messages.success(request, "Cupom de teste enviado para a impressora principal!")
    else:
        messages.info(
            request,
            "Cupom de teste colocado na fila. Ele será impresso assim que o agente no notebook ficar online.",
        )
    return redirect("painel_impressao")


@login_required
@permission_required("pedidos.change_estacaoimpressao", raise_exception=True)
@require_POST
def reenviar_trabalho_impressao(request, trabalho_id):
    trabalho = get_object_or_404(TrabalhoImpressao, pk=trabalho_id)
    trabalho.status = TrabalhoImpressao.Status.PENDENTE
    trabalho.tentativas = 0
    trabalho.erro_mensagem = ""
    trabalho.iniciado_em = None
    trabalho.concluido_em = None
    trabalho.save(
        update_fields=["status", "tentativas", "erro_mensagem", "iniciado_em", "concluido_em"]
    )
    messages.success(request, f"Trabalho #{trabalho.pk} recolocado na fila de impressão.")
    return redirect("painel_impressao")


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
# CATEGORIAS DE PRODUTOS
# ==============================================================================

@login_required
@permission_required("pedidos.add_categoriaproduto", raise_exception=True)
def criar_categoria(request):
    form = CategoriaProdutoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        categoria = form.save()
        messages.success(request, f"Categoria '{categoria.nome}' cadastrada com sucesso.")
        return redirect("produtos")
    return render(request, "pedidos/formulario.html", {
        "titulo": "Nova Categoria de Produto",
        "form": form,
        "voltar_url": "produtos",
    })


@login_required
@permission_required("pedidos.change_categoriaproduto", raise_exception=True)
def editar_categoria(request, categoria_id):
    categoria = get_object_or_404(CategoriaProduto, pk=categoria_id)
    form = CategoriaProdutoForm(request.POST or None, instance=categoria)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Categoria '{categoria.nome}' atualizada com sucesso.")
        return redirect("produtos")
    return render(request, "pedidos/formulario.html", {
        "titulo": f"Editar Categoria {categoria.nome}",
        "form": form,
        "voltar_url": "produtos",
    })


@login_required
@permission_required("pedidos.delete_categoriaproduto", raise_exception=True)
@require_POST
def excluir_categoria(request, categoria_id):
    categoria = get_object_or_404(CategoriaProduto, pk=categoria_id)
    nome = categoria.nome
    categoria.delete()
    messages.success(request, f"Categoria '{nome}' excluída com sucesso. Os produtos vinculados foram mantidos sem categoria.")
    return redirect("produtos")


# ==============================================================================
# PRODUTOS
# ==============================================================================

@login_required
@permission_required("pedidos.view_produto", raise_exception=True)
def produtos(request):
    categoria_id = request.GET.get("categoria")
    qs = Produto.objects.select_related("categoria").order_by("categoria__ordem", "categoria__nome", "nome")
    
    if categoria_id == "sem_categoria":
        qs = qs.filter(categoria__isnull=True)
    elif categoria_id:
        qs = qs.filter(categoria_id=categoria_id)

    categorias = CategoriaProduto.objects.prefetch_related("produtos").order_by("ordem", "nome")

    return render(request, "pedidos/produtos.html", {
        "produtos": qs,
        "categorias": categorias,
        "categoria_selecionada": categoria_id,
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
    data_str = request.GET.get("data")
    hoje = timezone.localdate()
    if data_str:
        try:
            data_filtro = timezone.datetime.strptime(data_str, "%Y-%m-%d").date()
        except ValueError:
            data_filtro = hoje
    else:
        data_filtro = hoje

    pagamentos = (
        Pagamento.objects.filter(registrado_em__date=data_filtro)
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
    data_extenso = f"{dias_semana[data_filtro.weekday()]}, {data_filtro.day} de {meses_ano[data_filtro.month - 1]} de {data_filtro.year}"

    por_forma = [
        {"nome": "Dinheiro", "total": totais["DINHEIRO"]},
        {"nome": "Pix", "total": totais["PIX"]},
        {"nome": "Cartão de débito", "total": totais["DEBITO"]},
        {"nome": "Cartão de crédito", "total": totais["CREDITO"]},
    ]

    # Faturamento Semana Atual (Segunda-feira a Domingo)
    inicio_semana = hoje - timedelta(days=hoje.weekday())
    fim_semana = inicio_semana + timedelta(days=6)
    faturamento_semana = (
        Pagamento.objects.filter(registrado_em__date__range=[inicio_semana, fim_semana])
        .aggregate(total=Sum("valor"))["total"]
        or Decimal("0.00")
    )

    # Faturamento Mês Atual
    faturamento_mes = (
        Pagamento.objects.filter(registrado_em__year=hoje.year, registrado_em__month=hoje.month)
        .aggregate(total=Sum("valor"))["total"]
        or Decimal("0.00")
    )

    # Faturamento Ano Atual
    faturamento_ano = (
        Pagamento.objects.filter(registrado_em__year=hoje.year)
        .aggregate(total=Sum("valor"))["total"]
        or Decimal("0.00")
    )

    # Histórico por dias (últimos 30 dias com registros ou dias recentes)
    historico_pagamentos = (
        Pagamento.objects.filter(registrado_em__date__gte=hoje - timedelta(days=30))
        .order_by("-registrado_em__date")
    )
    dias_dict = {}
    for p in historico_pagamentos:
        dia_dt = p.registrado_em.date()
        if dia_dt not in dias_dict:
            dias_dict[dia_dt] = {
                "data": dia_dt,
                "dia_semana": dias_semana[dia_dt.weekday()],
                "total": Decimal("0.00"),
                "qtd_vendas": 0,
                "pix": Decimal("0.00"),
                "dinheiro": Decimal("0.00"),
                "debito": Decimal("0.00"),
                "credito": Decimal("0.00"),
            }
        dias_dict[dia_dt]["total"] += p.valor
        dias_dict[dia_dt]["qtd_vendas"] += 1
        if p.forma == "PIX":
            dias_dict[dia_dt]["pix"] += p.valor
        elif p.forma == "DINHEIRO":
            dias_dict[dia_dt]["dinheiro"] += p.valor
        elif p.forma == "DEBITO":
            dias_dict[dia_dt]["debito"] += p.valor
        elif p.forma == "CREDITO":
            dias_dict[dia_dt]["credito"] += p.valor

    historico_dias = sorted(dias_dict.values(), key=lambda x: x["data"], reverse=True)

    return render(request, "pedidos/relatorio.html", {
        "data": data_filtro,
        "data_extenso": data_extenso,
        "recebido": recebido,
        "totais": totais,
        "por_forma": por_forma,
        "pagamentos": pagamentos,
        "eh_hoje": data_filtro == hoje,
        "faturamento_semana": faturamento_semana,
        "faturamento_mes": faturamento_mes,
        "faturamento_ano": faturamento_ano,
        "inicio_semana": inicio_semana,
        "fim_semana": fim_semana,
        "mes_atual_nome": meses_ano[hoje.month - 1],
        "ano_atual": hoje.year,
        "historico_dias": historico_dias,
    })
