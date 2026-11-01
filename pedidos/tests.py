from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import ItemPedido, Mesa, Pagamento, Pedido, Produto


class FluxoPorPerfilTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("configurar_perfis", stdout=StringIO())
        cls.usuarios = {}
        for nome in ("Administrador", "Atendimento", "Caixa"):
            usuario = User.objects.create_user(
                username=nome.lower(), password="SenhaDeTeste#123"
            )
            usuario.groups.add(Group.objects.get(name=nome))
            cls.usuarios[nome] = usuario
        cls.mesa = Mesa.objects.create(numero=4)
        cls.produto = Produto.objects.create(nome="Suco", preco=Decimal("12.00"))
        cls.pedido = Pedido.objects.create(mesa=cls.mesa)

    def entrar(self, nome):
        self.client.force_login(self.usuarios[nome])

    def test_login_logout_e_acesso_anonimo(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertRedirects(resposta, f"{reverse('login')}?next=/")
        self.assertTrue(self.client.login(
            username="atendimento", password="SenhaDeTeste#123"
        ))
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 200)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))

    def test_atendimento_lanca_itens_sem_acesso_ao_caixa(self):
        self.entrar("Atendimento")
        url = reverse("adicionar_item", args=[self.pedido.pk])
        resposta = self.client.post(url, {
            "produto": self.produto.pk, "quantidade": 2,
        })
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(ItemPedido.objects.get().subtotal, Decimal("24.00"))
        self.assertEqual(self.client.post(reverse(
            "registrar_pagamento", args=[self.pedido.pk]
        ), {"forma": "PIX", "valor": "10.00"}).status_code, 403)
        self.assertEqual(self.client.post(reverse(
            "fechar_pedido", args=[self.pedido.pk]
        )).status_code, 403)
        self.assertEqual(self.client.get(reverse("usuarios")).status_code, 403)
        self.assertNotContains(
            self.client.get(reverse("pedido_detalhe", args=[self.pedido.pk])),
            "Registrar pagamento",
        )

    def test_caixa_fecha_com_saldo_e_recebe_depois(self):
        self.entrar("Caixa")
        self.assertEqual(self.client.post(reverse(
            "fechar_pedido", args=[self.pedido.pk]
        )).status_code, 302)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, Pedido.Status.FECHADO)
        self.assertIsNotNone(self.pedido.fechado_em)
        self.assertEqual(self.client.post(reverse(
            "registrar_pagamento", args=[self.pedido.pk]
        ), {"forma": "PIX", "valor": "10.00"}).status_code, 302)
        self.assertEqual(Pagamento.objects.get().valor, Decimal("10.00"))
        self.assertEqual(self.client.post(reverse(
            "adicionar_item", args=[self.pedido.pk]
        ), {"produto": self.produto.pk, "quantidade": 1}).status_code, 403)
        self.assertEqual(self.client.get(reverse("produtos")).status_code, 403)

        self.entrar("Atendimento")
        self.assertEqual(self.client.post(reverse(
            "adicionar_item", args=[self.pedido.pk]
        ), {"produto": self.produto.pk, "quantidade": 1}).status_code, 302)
        self.assertFalse(ItemPedido.objects.exists())
        self.assertNotContains(
            self.client.get(reverse("pedido_detalhe", args=[self.pedido.pk])),
            "Adicionar item",
        )

    def test_administrador_cria_conta_com_perfil_sem_staff(self):
        self.entrar("Administrador")
        grupo = Group.objects.get(name="Caixa")
        resposta = self.client.post(reverse("criar_usuario"), {
            "username": "nova_pessoa", "first_name": "Nova", "last_name": "Pessoa",
            "email": "nova@example.com", "perfil": grupo.pk,
            "password1": "SenhaNova#987654", "password2": "SenhaNova#987654",
        })
        self.assertRedirects(resposta, reverse("usuarios"))
        conta = User.objects.get(username="nova_pessoa")
        self.assertTrue(conta.check_password("SenhaNova#987654"))
        self.assertFalse(conta.is_staff)
        self.assertFalse(conta.is_superuser)
        self.assertTrue(conta.groups.filter(pk=grupo.pk).exists())

    def test_perfis_podem_ser_reconfigurados_sem_duplicacao(self):
        call_command("configurar_perfis", stdout=StringIO())
        self.assertEqual(Group.objects.filter(
            name__in=["Administrador", "Atendimento", "Caixa"]
        ).count(), 3)
