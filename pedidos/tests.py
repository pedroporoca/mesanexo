from decimal import Decimal
from io import BytesIO, StringIO

from PIL import Image
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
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

    # --------------------------------------------------------------------------
    # Testes de Gerenciamento de Mesas (RF05)
    # --------------------------------------------------------------------------
    def test_gerenciamento_mesas_admin(self):
        self.entrar("Administrador")
        # Criar mesa
        resposta_criar = self.client.post(reverse("criar_mesa"), {"numero": 10})
        self.assertRedirects(resposta_criar, reverse("mesas"))
        mesa10 = Mesa.objects.get(numero=10)

        # Editar mesa
        resposta_editar = self.client.post(
            reverse("editar_mesa", args=[mesa10.pk]), {"numero": 15}
        )
        self.assertRedirects(resposta_editar, reverse("mesas"))
        mesa10.refresh_from_db()
        self.assertEqual(mesa10.numero, 15)

        # Excluir mesa sem pedidos
        resposta_excluir = self.client.post(reverse("excluir_mesa", args=[mesa10.pk]))
        self.assertRedirects(resposta_excluir, reverse("mesas"))
        self.assertFalse(Mesa.objects.filter(pk=mesa10.pk).exists())

        # Tentar excluir mesa que possui pedido (deve impedir)
        resposta_impedir = self.client.post(reverse("excluir_mesa", args=[self.mesa.pk]))
        self.assertRedirects(resposta_impedir, reverse("mesas"))
        self.assertTrue(Mesa.objects.filter(pk=self.mesa.pk).exists())

    def test_gerenciamento_mesas_sem_permissao(self):
        self.entrar("Atendimento")
        self.assertEqual(self.client.get(reverse("criar_mesa")).status_code, 403)
        self.assertEqual(self.client.post(reverse("criar_mesa"), {"numero": 20}).status_code, 403)
        self.assertEqual(self.client.post(reverse("editar_mesa", args=[self.mesa.pk]), {"numero": 20}).status_code, 403)
        self.assertEqual(self.client.post(reverse("excluir_mesa", args=[self.mesa.pk])).status_code, 403)

    # --------------------------------------------------------------------------
    # Testes de Gerenciamento de Produtos (RF04)
    # --------------------------------------------------------------------------
    def test_gerenciamento_produtos_admin(self):
        self.entrar("Administrador")
        # Criar produto
        resp_criar = self.client.post(reverse("criar_produto"), {
            "nome": "Cerveja Artesanal", "preco": "18.50", "ativo": True,
        })
        self.assertRedirects(resp_criar, reverse("produtos"))
        produto = Produto.objects.get(nome="Cerveja Artesanal")

        # Alternar status para inativo
        self.client.post(reverse("alternar_status_produto", args=[produto.pk]))
        produto.refresh_from_db()
        self.assertFalse(produto.ativo)

        # Excluir produto sem lançamentos
        self.client.post(reverse("excluir_produto", args=[produto.pk]))
        self.assertFalse(Produto.objects.filter(pk=produto.pk).exists())

    def test_gerenciamento_produtos_sem_permissao(self):
        self.entrar("Caixa")
        self.assertEqual(self.client.get(reverse("produtos")).status_code, 403)
        self.assertEqual(self.client.post(reverse("alternar_status_produto", args=[self.produto.pk])).status_code, 403)

    # --------------------------------------------------------------------------
    # Testes de Gerenciamento de Usuários (RF03)
    # --------------------------------------------------------------------------
    def test_gerenciamento_usuarios_admin(self):
        self.entrar("Administrador")
        usuario_alvo = self.usuarios["Atendimento"]
        grupo_caixa = Group.objects.get(name="Caixa")

        # Editar dados e perfil do colaborador
        resp_editar = self.client.post(reverse("editar_usuario", args=[usuario_alvo.pk]), {
            "first_name": "NovoNome",
            "last_name": "Sobrenome",
            "email": "editado@bar.com",
            "perfil": grupo_caixa.pk,
            "is_active": True,
        })
        self.assertRedirects(resp_editar, reverse("usuarios"))
        usuario_alvo.refresh_from_db()
        self.assertEqual(usuario_alvo.first_name, "NovoNome")
        self.assertTrue(usuario_alvo.groups.filter(name="Caixa").exists())

        # Alternar status (desativar)
        self.client.post(reverse("alternar_status_usuario", args=[usuario_alvo.pk]))
        usuario_alvo.refresh_from_db()
        self.assertFalse(usuario_alvo.is_active)

        # Impedir auto-desativação do administrador logado
        admin_user = self.usuarios["Administrador"]
        self.client.post(reverse("alternar_status_usuario", args=[admin_user.pk]))
        admin_user.refresh_from_db()
        self.assertTrue(admin_user.is_active)

    # --------------------------------------------------------------------------
    # Testes das Propriedades de Totalização do Modelo Pedido (RF08)
    # --------------------------------------------------------------------------
    def test_totalizacao_e_saldo_pendente(self):
        pedido = Pedido.objects.create(mesa=self.mesa)
        ItemPedido.objects.create(pedido=pedido, produto=self.produto, quantidade=2)
        Pagamento.objects.create(pedido=pedido, forma="PIX", valor=Decimal("14.00"))

        pedido.refresh_from_db()
        self.assertEqual(pedido.total, Decimal("24.00"))
        self.assertEqual(pedido.total_pago, Decimal("14.00"))
        self.assertEqual(pedido.valor_pago, Decimal("14.00"))
        self.assertEqual(pedido.saldo_pendente, Decimal("10.00"))


class ApiProdutoImagemTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("configurar_perfis", stdout=StringIO())
        cls.admin = User.objects.create_user(
            username="admin_api", password="SenhaForte#123"
        )
        cls.admin.groups.add(Group.objects.get(name="Administrador"))

        cls.atendente = User.objects.create_user(
            username="garcom_api", password="SenhaForte#123"
        )
        cls.atendente.groups.add(Group.objects.get(name="Atendimento"))

    def _criar_imagem_teste(self):
        buffer = BytesIO()
        img = Image.new("RGB", (50, 50), color="orange")
        img.save(buffer, format="JPEG")
        return SimpleUploadedFile("cerveja_teste.jpg", buffer.getvalue(), content_type="image/jpeg")

    def test_api_buscar_imagens_endpoint(self):
        url = reverse("api-buscar-imagens")
        resp = self.client.get(url, {"q": "caipirinha"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("resultados", data)
        self.assertEqual(data["termo"], "caipirinha")
        self.assertGreater(len(data["resultados"]), 0)

    def test_otimizacao_consulta_gastronomica_e_filtro_anti_ruido(self):
        from pedidos.image_search import _item_valido, otimizar_consulta_gastronomica

        # Verifica contextualização gastronômica
        self.assertIn("cerveja", otimizar_consulta_gastronomica("Brahma"))
        self.assertIn("drink", otimizar_consulta_gastronomica("Caipirinha"))
        self.assertIn("porção", otimizar_consulta_gastronomica("Torresmo"))
        self.assertIn("garrafa", otimizar_consulta_gastronomica("Água Mineral"))

        # Verifica filtro anti-ruído (rejeita galinhas, templates, canva e vetores)
        self.assertFalse(_item_valido("Galinha Brahma gigante no pasto", "https://site.com/img.jpg"))
        self.assertFalse(_item_valido("Template de cardápio para restaurante", "https://site.com/img.jpg"))
        self.assertFalse(_item_valido("Vetor cerveja copo desenho", "https://site.com/img.jpg"))
        self.assertFalse(_item_valido("Foto cerveja gelada", "https://canva.com/design/123"))

        # Aceita fotos comerciais e de produtos
        self.assertTrue(_item_valido("Cerveja Brahma Chopp Lata 350ml", "https://site.com/foto.jpg"))

    def test_api_criar_produto_com_busca_automatica(self):
        self.client.force_login(self.admin)
        url = reverse("api-produto-list")
        resp = self.client.post(url, {
            "nome": "Cerveja Heineken",
            "preco": "14.50",
            "auto_buscar_imagem": True,
        }, content_type="application/json")

        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["nome"], "Cerveja Heineken")
        self.assertIsNotNone(data["imagem_url"])
        self.assertTrue(data["imagem_url"].startswith("http"))

    def test_api_alterar_foto_manualmente_via_url_e_arquivo(self):
        self.client.force_login(self.admin)
        produto = Produto.objects.create(nome="Drink Especial", preco=Decimal("25.00"))

        url_alterar = reverse("api-produto-alterar-foto", args=[produto.pk])

        # 1. Alterar foto passando URL
        nova_url = "https://images.unsplash.com/photo-1551024709-8f23befc6f87"
        resp_url = self.client.post(url_alterar, {
            "foto_url": nova_url
        }, content_type="application/json")
        self.assertEqual(resp_url.status_code, 200)
        produto.refresh_from_db()
        self.assertEqual(produto.foto_url, nova_url)
        self.assertEqual(produto.imagem_url, nova_url)

        # 2. Alterar foto enviando arquivo
        foto_upload = self._criar_imagem_teste()
        resp_file = self.client.post(url_alterar, {
            "foto": foto_upload
        })
        self.assertEqual(resp_file.status_code, 200)
        produto.refresh_from_db()
        self.assertTrue(bool(produto.foto))
        self.assertIn(".jpg", produto.imagem_url)

        # 3. Remover foto
        resp_remover = self.client.post(url_alterar, {
            "remover_foto": True
        }, content_type="application/json")
        self.assertEqual(resp_remover.status_code, 200)
        produto.refresh_from_db()
        self.assertFalse(bool(produto.foto))
        self.assertIsNone(produto.foto_url)
        self.assertIsNone(produto.imagem_url)

    def test_api_permissao_para_alterar_foto(self):
        produto = Produto.objects.create(nome="Petisco", preco=Decimal("30.00"))
        url_alterar = reverse("api-produto-alterar-foto", args=[produto.pk])

        # Usuário sem permissão de Administrador (Atendimento)
        self.client.force_login(self.atendente)
        resp = self.client.post(url_alterar, {"foto_url": "https://exemplo.com/foto.jpg"}, content_type="application/json")
        self.assertEqual(resp.status_code, 403)

