from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


PERFIS = {
    "Administrador": {
        "auth": {"add_user", "change_user", "delete_user", "view_user"},
        "pedidos": {
            "add_categoriaproduto", "change_categoriaproduto", "delete_categoriaproduto", "view_categoriaproduto",
            "add_produto", "change_produto", "delete_produto", "view_produto",
            "add_mesa", "change_mesa", "delete_mesa", "view_mesa",
            "add_pedido", "change_pedido", "view_pedido", "fechar_pedido",
            "add_itempedido", "change_itempedido", "delete_itempedido", "view_itempedido",
            "add_pagamento", "view_pagamento", "ver_relatorios",
            "add_estacaoimpressao", "change_estacaoimpressao", "delete_estacaoimpressao", "view_estacaoimpressao",
            "add_trabalhoimpressao", "change_trabalhoimpressao", "delete_trabalhoimpressao", "view_trabalhoimpressao",
        },
    },
    "Atendimento": {
        "pedidos": {
            "view_categoriaproduto", "view_mesa", "view_produto", "add_pedido", "view_pedido",
            "add_itempedido", "change_itempedido", "delete_itempedido", "view_itempedido",
            "add_trabalhoimpressao", "view_trabalhoimpressao",
        },
    },
    "Caixa": {
        "pedidos": {
            "view_mesa", "view_pedido", "view_itempedido",
            "add_pagamento", "view_pagamento", "fechar_pedido",
            "add_trabalhoimpressao", "view_trabalhoimpressao",
        },
    },
}


class Command(BaseCommand):
    help = "Cria os três perfis do MesaNexo e sincroniza suas permissões."

    def handle(self, *args, **options):
        for nome, por_app in PERFIS.items():
            permissoes = []
            for app_label, codigos in por_app.items():
                encontradas = list(Permission.objects.filter(
                    content_type__app_label=app_label,
                    codename__in=codigos,
                ))
                faltantes = codigos - {p.codename for p in encontradas}
                if faltantes:
                    raise ValueError(
                        f"Permissões ausentes em {app_label}: {sorted(faltantes)}. "
                        "Execute python manage.py migrate antes."
                    )
                permissoes.extend(encontradas)

            grupo, _ = Group.objects.get_or_create(name=nome)
            grupo.permissions.set(permissoes)
            self.stdout.write(self.style.SUCCESS(f"Perfil {nome} configurado."))
