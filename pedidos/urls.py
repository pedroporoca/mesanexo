from django.urls import path

from . import views


urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("mesas/", views.mesas, name="mesas"),
    path("mesas/<int:mesa_id>/abrir/", views.abrir_pedido, name="abrir_pedido"),
    path("pedidos/", views.pedidos, name="pedidos"),
    path("pedidos/<int:pedido_id>/", views.pedido_detalhe, name="pedido_detalhe"),
    path("pedidos/<int:pedido_id>/itens/", views.adicionar_item, name="adicionar_item"),
    path("pedidos/<int:pedido_id>/pagamentos/", views.registrar_pagamento, name="registrar_pagamento"),
    path("pedidos/<int:pedido_id>/fechar/", views.fechar_pedido, name="fechar_pedido"),
    path("produtos/", views.produtos, name="produtos"),
    path("produtos/novo/", views.criar_produto, name="criar_produto"),
    path("produtos/<int:produto_id>/editar/", views.editar_produto, name="editar_produto"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/novo/", views.criar_usuario, name="criar_usuario"),
    path("relatorio/", views.relatorio, name="relatorio"),
]
