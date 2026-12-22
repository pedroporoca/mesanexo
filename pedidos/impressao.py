from datetime import timedelta
from decimal import Decimal
import textwrap

from django.db import transaction
from django.utils import timezone

from .models import EstacaoImpressao, Pedido, TrabalhoImpressao


TIMEOUT_IMPRIMINDO_SEGUNDOS = 60
MAX_TENTATIVAS = 3


def _fmt_moeda(valor):
    quantia = Decimal(valor or 0)
    return f"R$ {quantia:.2f}".replace(".", ",")


def _linha_colunas(esquerda, direita, largura):
    esquerda = str(esquerda)
    direita = str(direita)
    espacos = largura - len(esquerda) - len(direita)
    if espacos >= 1:
        return f"{esquerda}{' ' * espacos}{direita}"
    max_esq = max(1, largura - len(direita) - 1)
    return f"{esquerda[:max_esq]} {direita}"


def _centralizar(texto, largura):
    texto = str(texto).strip()
    if len(texto) >= largura:
        return texto[:largura]
    return texto.center(largura)


def obter_estacao_principal():
    """Retorna a estação de impressão principal ativa, criando uma padrão se não existir."""
    estacao = EstacaoImpressao.objects.filter(ativa=True).order_by("id").first()
    if estacao is None:
        estacao = EstacaoImpressao.objects.order_by("id").first()
    if estacao is None:
        estacao = EstacaoImpressao.objects.create(nome="Impressora Principal")
    return estacao


def formatar_texto_cupom(payload, largura=48):
    """
    Formata o payload de um TrabalhoImpressao em texto monoespaçado pronto para
    impressoras térmicas (58mm = 32 col, 80mm = 48 col) ou driver texto/GDI.
    """
    largura = int(payload.get("largura_colunas") or largura or 48)
    sep = "-" * largura
    sep_duplo = "=" * largura
    tipo = payload.get("tipo", "")
    linhas = []

    if tipo == TrabalhoImpressao.Tipo.COZINHA:
        linhas.append(sep_duplo)
        if payload.get("eh_reimpressao"):
            linhas.append(_centralizar("*** SEGUNDA VIA / REIMPRESSAO ***", largura))
        else:
            linhas.append(_centralizar("PRODUCAO - COZINHA / BAR", largura))
        linhas.append(_centralizar(str(payload.get("mesa", "")).upper(), largura))
        linhas.append(sep_duplo)
        linhas.append(f"Pedido #{payload.get('pedido_id')} | {payload.get('data_hora', '')}")
        linhas.append(f"Atendente: {payload.get('atendente', '')}")
        linhas.append(sep)
        for item in payload.get("itens", []):
            prefixo = f"{item['quantidade']}x "
            nome = str(item["nome"]).upper()
            partes = textwrap.wrap(nome, width=max(10, largura - len(prefixo))) or [""]
            linhas.append(f"{prefixo}{partes[0]}")
            for extra in partes[1:]:
                linhas.append(f"{' ' * len(prefixo)}{extra}")
        linhas.append(sep)
        linhas.append(_centralizar("Ticket de Producao - MesaNexo", largura))

    elif tipo == TrabalhoImpressao.Tipo.CONTA:
        linhas.append(sep_duplo)
        linhas.append(_centralizar("CONFERENCIA DE MESA", largura))
        linhas.append(_centralizar(str(payload.get("mesa", "")).upper(), largura))
        linhas.append(sep_duplo)
        linhas.append(f"Pedido #{payload.get('pedido_id')} | {payload.get('data_hora', '')}")
        linhas.append(
            f"Inicio: {payload.get('inicio', '')} ({payload.get('duracao', '')}) | Atend: {payload.get('atendente', '')}"
        )
        linhas.append(sep)
        linhas.append(_linha_colunas("QTD ITEM", "SUBTOTAL", largura))
        linhas.append(sep)
        itens = payload.get("itens", [])
        if itens:
            for item in itens:
                esq = f"{item['quantidade']}x {item['nome']}"
                dir_val = _fmt_moeda(item["subtotal"])
                linhas.append(_linha_colunas(esq, dir_val, largura))
        else:
            linhas.append(_centralizar("Nenhum item consumido.", largura))
        linhas.append(sep)
        linhas.append(_linha_colunas("TOTAL CONSUMIDO", _fmt_moeda(payload.get("total", "0.00")), largura))

        pagamentos = payload.get("pagamentos", [])
        if pagamentos:
            linhas.append("Pagamentos realizados:")
            for pag in pagamentos:
                linhas.append(
                    _linha_colunas(
                        f"  {pag['hora']} {pag['forma']}",
                        _fmt_moeda(pag["valor"]),
                        largura,
                    )
                )
            linhas.append(
                _linha_colunas("TOTAL PAGO", f"- {_fmt_moeda(payload.get('total_pago', '0.00'))}", largura)
            )

        saldo = Decimal(str(payload.get("saldo_pendente", "0.00")))
        linhas.append(sep_duplo)
        if saldo > 0:
            linhas.append(_linha_colunas("A PAGAR", _fmt_moeda(saldo), largura))
        else:
            linhas.append(_linha_colunas("CONTA LIQUIDADA", "R$ 0,00", largura))
        linhas.append(sep_duplo)
        linhas.append(_centralizar("PIX | Dinheiro | Cartao", largura))
        linhas.append(_centralizar("Sem valor fiscal", largura))
        linhas.append(_centralizar("Obrigado pela preferencia!", largura))

    else:
        linhas.append(sep_duplo)
        linhas.append(_centralizar("MESANEXO - TESTE DE IMPRESSAO", largura))
        linhas.append(sep_duplo)
        linhas.append(f"Estacao: {payload.get('estacao_nome', 'Impressora Principal')}")
        linhas.append(f"Data/Hora: {payload.get('data_hora', '')}")
        linhas.append(f"Solicitado por: {payload.get('atendente', '')}")
        linhas.append(f"Largura configurada: {largura} colunas")
        linhas.append(sep)
        linhas.append(_centralizar("Impressao remota funcionando!", largura))
        linhas.append(sep_duplo)

    return "\n".join(linhas)


def _nome_atendente(usuario):
    if not usuario or not getattr(usuario, "is_authenticated", False):
        return "Sistema"
    return (usuario.get_full_name() or usuario.first_name or usuario.username).strip()


def enfileirar_impressao_cozinha(pedido_id, usuario, todos=False):
    """
    Cria um TrabalhoImpressao de comanda da cozinha/bar na fila.
    Quando todos=False, envia somente itens novos (impresso=False) e os marca como impressos.
    Retorna (trabalho, motivo_vazio). Se não houver itens para imprimir, retorna (None, mensagem).
    """
    estacao = obter_estacao_principal()
    agora = timezone.localtime(timezone.now())

    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().select_related("mesa").get(pk=pedido_id)
        if todos:
            itens = list(pedido.itens.select_related("produto").order_by("criado_em"))
            if not itens:
                return None, "Este pedido ainda não possui itens para imprimir."
            eh_reimpressao = True
        else:
            itens = list(
                pedido.itens.filter(impresso=False).select_related("produto").order_by("criado_em")
            )
            if not itens:
                return None, "Nenhum item novo pendente de impressão."
            eh_reimpressao = False
            pedido.itens.filter(pk__in=[i.pk for i in itens]).update(impresso=True)

        payload = {
            "tipo": TrabalhoImpressao.Tipo.COZINHA,
            "largura_colunas": estacao.largura_colunas,
            "pedido_id": pedido.pk,
            "mesa": pedido.mesa.nome_exibicao,
            "atendente": _nome_atendente(usuario),
            "data_hora": agora.strftime("%d/%m/%Y %H:%M:%S"),
            "eh_reimpressao": eh_reimpressao,
            "itens": [
                {
                    "quantidade": item.quantidade,
                    "nome": item.produto.nome,
                }
                for item in itens
            ],
        }
        payload["texto_formatado"] = formatar_texto_cupom(payload, estacao.largura_colunas)

        trabalho = TrabalhoImpressao.objects.create(
            estacao=estacao,
            pedido=pedido,
            tipo=TrabalhoImpressao.Tipo.COZINHA,
            status=TrabalhoImpressao.Status.PENDENTE,
            solicitado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
            reimpressao=eh_reimpressao,
            payload=payload,
        )

    return trabalho, None


def enfileirar_impressao_conta(pedido_id, usuario):
    """Cria um TrabalhoImpressao de conferência de conta na fila."""
    estacao = obter_estacao_principal()
    agora = timezone.localtime(timezone.now())

    with transaction.atomic():
        pedido = Pedido.objects.select_related("mesa").get(pk=pedido_id)
        itens = list(pedido.itens.select_related("produto").order_by("criado_em"))
        pagamentos = list(pedido.pagamentos.order_by("registrado_em"))

        fim = pedido.fechado_em or timezone.now()
        delta = fim - pedido.criado_em
        horas, resto = divmod(max(0, int(delta.total_seconds())), 3600)
        minutos, _ = divmod(resto, 60)
        duracao = f"{horas}h {minutos}min" if horas > 0 else f"{minutos}min"

        inicio_local = timezone.localtime(pedido.criado_em)

        payload = {
            "tipo": TrabalhoImpressao.Tipo.CONTA,
            "largura_colunas": estacao.largura_colunas,
            "pedido_id": pedido.pk,
            "mesa": pedido.mesa.nome_exibicao,
            "atendente": _nome_atendente(usuario),
            "data_hora": agora.strftime("%d/%m/%Y %H:%M"),
            "inicio": inicio_local.strftime("%H:%M"),
            "duracao": duracao,
            "itens": [
                {
                    "quantidade": item.quantidade,
                    "nome": item.produto.nome,
                    "preco_unitario": f"{item.preco_unitario:.2f}",
                    "subtotal": f"{item.subtotal:.2f}",
                }
                for item in itens
            ],
            "pagamentos": [
                {
                    "hora": timezone.localtime(pag.registrado_em).strftime("%H:%M"),
                    "forma": pag.get_forma_display(),
                    "valor": f"{pag.valor:.2f}",
                }
                for pag in pagamentos
            ],
            "total": f"{pedido.total:.2f}",
            "total_pago": f"{pedido.total_pago:.2f}",
            "saldo_pendente": f"{pedido.saldo_pendente:.2f}",
        }
        payload["texto_formatado"] = formatar_texto_cupom(payload, estacao.largura_colunas)

        trabalho = TrabalhoImpressao.objects.create(
            estacao=estacao,
            pedido=pedido,
            tipo=TrabalhoImpressao.Tipo.CONTA,
            status=TrabalhoImpressao.Status.PENDENTE,
            solicitado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
            reimpressao=False,
            payload=payload,
        )

    return trabalho


def enfileirar_impressao_teste(estacao, usuario):
    """Cria um TrabalhoImpressao de teste para validar a conexão do agente com a impressora USB."""
    agora = timezone.localtime(timezone.now())
    payload = {
        "tipo": TrabalhoImpressao.Tipo.TESTE,
        "largura_colunas": estacao.largura_colunas,
        "estacao_nome": estacao.nome,
        "atendente": _nome_atendente(usuario),
        "data_hora": agora.strftime("%d/%m/%Y %H:%M:%S"),
    }
    payload["texto_formatado"] = formatar_texto_cupom(payload, estacao.largura_colunas)

    return TrabalhoImpressao.objects.create(
        estacao=estacao,
        pedido=None,
        tipo=TrabalhoImpressao.Tipo.TESTE,
        status=TrabalhoImpressao.Status.PENDENTE,
        solicitado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
        reimpressao=False,
        payload=payload,
    )


def liberar_trabalhos_travados(estacao):
    """
    Recupera trabalhos presos em IMPRIMINDO caso o agente tenha perdido energia ou travado.
    """
    limite = timezone.now() - timedelta(seconds=TIMEOUT_IMPRIMINDO_SEGUNDOS)
    travados = TrabalhoImpressao.objects.filter(
        estacao=estacao,
        status=TrabalhoImpressao.Status.IMPRIMINDO,
        iniciado_em__lt=limite,
    )
    for trabalho in travados:
        if trabalho.tentativas >= MAX_TENTATIVAS:
            trabalho.status = TrabalhoImpressao.Status.ERRO
            trabalho.erro_mensagem = "Tempo limite excedido aguardando confirmação do agente."
            trabalho.concluido_em = timezone.now()
            trabalho.save(update_fields=["status", "erro_mensagem", "concluido_em"])
        else:
            trabalho.status = TrabalhoImpressao.Status.PENDENTE
            trabalho.iniciado_em = None
            trabalho.save(update_fields=["status", "iniciado_em"])


def reservar_proximo_trabalho(estacao):
    """
    Reserva atomicamente o próximo trabalho PENDENTE para a estação, evitando impressão duplicada.
    """
    liberar_trabalhos_travados(estacao)
    with transaction.atomic():
        trabalho = (
            TrabalhoImpressao.objects.select_for_update()
            .filter(estacao=estacao, status=TrabalhoImpressao.Status.PENDENTE)
            .order_by("criado_em", "id")
            .first()
        )
        if trabalho is None:
            return None

        trabalho.status = TrabalhoImpressao.Status.IMPRIMINDO
        trabalho.tentativas += 1
        trabalho.iniciado_em = timezone.now()
        trabalho.erro_mensagem = ""
        trabalho.save(update_fields=["status", "tentativas", "iniciado_em", "erro_mensagem"])
        return trabalho
