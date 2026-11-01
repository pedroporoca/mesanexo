from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("pedidos", "0006_pedido_fechado_em"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="pedido",
            options={"permissions": [
                ("fechar_pedido", "Pode fechar pedidos"),
                ("ver_relatorios", "Pode consultar relatórios"),
            ]},
        ),
    ]
