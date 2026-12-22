from django.urls import path

from . import views


urlpatterns = [
    # Início
    path("", views.inicio, name="inicio"),

    # Mesas
    path("mesas/", views.mesas, name="mesas"),
    path("mesas/nova/", views.criar_mesa, name="criar_mesa"),
    path("mesas/<int:mesa_id>/editar/", views.editar_mesa, name="editar_mesa"),
    path("mesas/<int:mesa_id>/excluir/", views.excluir_mesa, name="excluir_mesa"),
    path("mesas/<int:mesa_id>/abrir/", views.abrir_pedido, name="abrir_pedido"),

    # Pedidos
    path("pedidos/", views.pedidos, name="pedidos"),
    path("pedidos/<int:pedido_id>/", views.pedido_detalhe, name="pedido_detalhe"),
    path("pedidos/<int:pedido_id>/itens/", views.adicionar_item, name="adicionar_item"),
    path("pedidos/<int:pedido_id>/itens/<int:item_id>/remover/", views.remover_item, name="remover_item"),
    path("pedidos/<int:pedido_id>/itens/<int:item_id>/quantidade/", views.alterar_quantidade_item, name="alterar_quantidade_item"),
    path("pedidos/<int:pedido_id>/imprimir-cozinha/", views.imprimir_cozinha, name="imprimir_cozinha"),
    path("pedidos/<int:pedido_id>/imprimir-conta/", views.imprimir_conta, name="imprimir_conta"),
    path("pedidos/<int:pedido_id>/enfileirar-cozinha/", views.enfileirar_cozinha, name="enfileirar_cozinha"),
    path("pedidos/<int:pedido_id>/enfileirar-conta/", views.enfileirar_conta, name="enfileirar_conta"),
    path("pedidos/<int:pedido_id>/pagamentos/", views.registrar_pagamento, name="registrar_pagamento"),
    path("pedidos/<int:pedido_id>/fechar/", views.fechar_pedido, name="fechar_pedido"),

    # Impressora / Fila de Impressão Remota
    path("impressao/", views.painel_impressao, name="painel_impressao"),
    path("impressao/configurar/", views.configurar_estacao_impressao, name="configurar_estacao_impressao"),
    path("impressao/gerar-token/", views.regenerar_token_estacao, name="regenerar_token_estacao"),
    path("impressao/teste/", views.testar_impressao, name="testar_impressao"),
    path(
        "impressao/trabalhos/<int:trabalho_id>/reenviar/",
        views.reenviar_trabalho_impressao,
        name="reenviar_trabalho_impressao",
    ),

    # Produtos & Categorias
    path("produtos/", views.produtos, name="produtos"),
    path("produtos/categorias/nova/", views.criar_categoria, name="criar_categoria"),
    path("produtos/categorias/<int:categoria_id>/editar/", views.editar_categoria, name="editar_categoria"),
    path("produtos/categorias/<int:categoria_id>/excluir/", views.excluir_categoria, name="excluir_categoria"),
    path("produtos/novo/", views.criar_produto, name="criar_produto"),
    path("produtos/<int:produto_id>/editar/", views.editar_produto, name="editar_produto"),
    path("produtos/<int:produto_id>/alternar-status/", views.alternar_status_produto, name="alternar_status_produto"),
    path("produtos/<int:produto_id>/excluir/", views.excluir_produto, name="excluir_produto"),

    # Usuários
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/novo/", views.criar_usuario, name="criar_usuario"),
    path("usuarios/<int:user_id>/editar/", views.editar_usuario, name="editar_usuario"),
    path("usuarios/<int:user_id>/alternar-status/", views.alternar_status_usuario, name="alternar_status_usuario"),
    path("usuarios/<int:user_id>/senha/", views.redefinir_senha_usuario, name="redefinir_senha_usuario"),

    # Relatórios
    path("relatorio/", views.relatorio, name="relatorio"),
]
