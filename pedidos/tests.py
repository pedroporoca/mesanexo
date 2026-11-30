from decimal import Decimal
from io import BytesIO, StringIO

from PIL import Image
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import CategoriaProduto, ItemPedido, Mesa, Pagamento, Pedido, Produto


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
        mesa10 = Mesa.objects.get(numero="10")

        # Editar mesa
        resposta_editar = self.client.post(
            reverse("editar_mesa", args=[mesa10.pk]), {"numero": "15"}
        )
        self.assertRedirects(resposta_editar, reverse("mesas"))
        mesa10.refresh_from_db()
        self.assertEqual(mesa10.numero, "15")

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

    def test_buscar_imagens_web_parsing_beautifulsoup(self):
        from unittest.mock import Mock, patch

        from pedidos.image_search import buscar_imagens_web

        html_simulado = """
        <html>
            <body>
                <a class="iusc" m="{&quot;turl&quot;:&quot;https://tse1.mm.bing.net/th?id=1&quot;,&quot;murl&quot;:&quot;https://site.com/heineken.jpg&quot;,&quot;t&quot;:&quot;\ue000Cerveja Heineken\ue001 Long Neck&quot;}"></a>
                <a class="iusc" m='{"turl":"https://tse1.mm.bing.net/th?id=2","murl":"https://canva.com/template.jpg","t":"Template Cerveja"}'></a>
                <a class="iusc" m="{json invalido"></a>
                <div m="nao-eh-json"></div>
                <a class="iusc" m='{"turl":"https://tse1.mm.bing.net/th?id=3","murl":"https://site.com/chope.jpg","desc":"Chope Gelado"}'></a>
                <a class="iusc" m='{"turl":"https://tse1.mm.bing.net/th?id=4","murl":"https://site.com/extra.jpg","t":"Extra acima do limite"}'></a>
            </body>
        </html>
        """
        mock_response = Mock()
        mock_response.text = html_simulado
        mock_response.raise_for_status.return_value = None

        with patch("pedidos.image_search.requests.get", return_value=mock_response):
            resultados = buscar_imagens_web("Heineken", limite=2)

        self.assertEqual(len(resultados), 2)
        self.assertEqual(resultados[0]["title"], "Cerveja Heineken Long Neck")
        self.assertEqual(resultados[0]["thumb"], "https://tse1.mm.bing.net/th?id=1")
        self.assertEqual(resultados[0]["url"], "https://site.com/heineken.jpg")
        self.assertEqual(resultados[0]["fonte"], "Busca Comercial Web")
        self.assertEqual(resultados[1]["title"], "Chope Gelado")
        self.assertEqual(resultados[1]["url"], "https://site.com/chope.jpg")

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


class FuncionalidadesAvancadasMVPTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("configurar_perfis", stdout=StringIO())
        cls.admin = User.objects.create_user(username="admin_mvp", password="SenhaForte#123")
        cls.admin.groups.add(Group.objects.get(name="Administrador"))

        cls.atendente = User.objects.create_user(username="garcom_mvp", password="SenhaForte#123")
        cls.atendente.groups.add(Group.objects.get(name="Atendimento"))

        cls.mesa = Mesa.objects.create(numero="Balcão VIP")
        cls.produto_batata = Produto.objects.create(
            nome="Porção de Batata",
            preco=Decimal("25.00"),
            estoque=10,
            controlar_estoque=True,
        )
        cls.produto_caldinho = Produto.objects.create(
            nome="Caldinho de Feijão",
            preco=Decimal("12.00"),
            estoque=15,
            controlar_estoque=True,
        )

    def test_mesa_com_nome_personalizado(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("criar_mesa"), {"numero": "Deck Varanda 04"})
        self.assertRedirects(resp, reverse("mesas"))
        mesa = Mesa.objects.get(numero="Deck Varanda 04")
        self.assertEqual(mesa.nome_exibicao, "Deck Varanda 04")

        # Teste com número simples
        mesa_num = Mesa.objects.create(numero="7")
        self.assertEqual(mesa_num.nome_exibicao, "Mesa 07")

    def test_controle_estoque_ao_adicionar_alterar_e_remover(self):
        self.client.force_login(self.atendente)
        pedido = Pedido.objects.create(mesa=self.mesa)

        # 1. Adicionar item ao pedido -> baixa no estoque
        url_add = reverse("adicionar_item", args=[pedido.pk])
        resp_add = self.client.post(url_add, {
            "produto": self.produto_batata.pk,
            "quantidade": 3,
        })
        self.assertRedirects(resp_add, reverse("pedido_detalhe", args=[pedido.pk]))
        self.produto_batata.refresh_from_db()
        self.assertEqual(self.produto_batata.estoque, 7)  # 10 - 3 = 7

        item = pedido.itens.get(produto=self.produto_batata)
        self.assertEqual(item.quantidade, 3)

        # 2. Alterar quantidade (+2) -> mais baixa no estoque
        url_qtd = reverse("alterar_quantidade_item", args=[pedido.pk, item.pk])
        resp_qtd = self.client.post(url_qtd, {"delta": 2})
        self.assertRedirects(resp_qtd, reverse("pedido_detalhe", args=[pedido.pk]))
        self.produto_batata.refresh_from_db()
        self.assertEqual(self.produto_batata.estoque, 5)  # 7 - 2 = 5
        item.refresh_from_db()
        self.assertEqual(item.quantidade, 5)

        # 3. Alterar quantidade (-1) -> devolve 1 ao estoque
        self.client.post(url_qtd, {"delta": -1})
        self.produto_batata.refresh_from_db()
        self.assertEqual(self.produto_batata.estoque, 6)  # 5 + 1 = 6
        item.refresh_from_db()
        self.assertEqual(item.quantidade, 4)

        # 4. Remover item -> estorna integralmente ao estoque
        url_del = reverse("remover_item", args=[pedido.pk, item.pk])
        resp_del = self.client.post(url_del)
        self.assertRedirects(resp_del, reverse("pedido_detalhe", args=[pedido.pk]))
        self.produto_batata.refresh_from_db()
        self.assertEqual(self.produto_batata.estoque, 10)  # De volta aos 10 originais!
        self.assertFalse(pedido.itens.filter(pk=item.pk).exists())

        # 5. Tentar pedir mais que o estoque disponível (deve barrar)
        resp_insuf = self.client.post(url_add, {
            "produto": self.produto_batata.pk,
            "quantidade": 20,
        })
        self.assertRedirects(resp_insuf, reverse("pedido_detalhe", args=[pedido.pk]))
        self.produto_batata.refresh_from_db()
        self.assertEqual(self.produto_batata.estoque, 10)  # Estoque preservado
        self.assertFalse(pedido.itens.exists())

    def test_comanda_cozinha_impressao_fracionada_conforme_itens_saem(self):
        self.client.force_login(self.atendente)
        pedido = Pedido.objects.create(mesa=self.mesa)

        # Adiciona primeiro item (Batata)
        self.client.post(reverse("adicionar_item", args=[pedido.pk]), {
            "produto": self.produto_batata.pk, "quantidade": 1,
        })
        item_batata = pedido.itens.get(produto=self.produto_batata)
        self.assertFalse(item_batata.impresso)

        # 1. Imprime comanda para a cozinha -> deve conter a batata e marcá-la como impressa
        url_cozinha = reverse("imprimir_cozinha", args=[pedido.pk])
        resp1 = self.client.get(url_cozinha)
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, "Porção de Batata")
        item_batata.refresh_from_db()
        self.assertTrue(item_batata.impresso)

        # 2. Depois de um tempo, o cliente pede um Caldinho de Feijão
        self.client.post(reverse("adicionar_item", args=[pedido.pk]), {
            "produto": self.produto_caldinho.pk, "quantidade": 2,
        })
        item_caldinho = pedido.itens.get(produto=self.produto_caldinho)
        self.assertFalse(item_caldinho.impresso)

        # 3. Nova impressão da comanda -> SÓ deve conter o Caldinho (a Batata já foi produzida!)
        resp2 = self.client.get(url_cozinha)
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Caldinho de Feijão")
        self.assertNotContains(resp2, "Porção de Batata")  # Não repete a batata!
        item_caldinho.refresh_from_db()
        self.assertTrue(item_caldinho.impresso)

        # 4. Reimpressão de todos os itens com ?todos=1
        resp3 = self.client.get(url_cozinha, {"todos": "1"})
        self.assertContains(resp3, "Porção de Batata")
        self.assertContains(resp3, "Caldinho de Feijão")
        self.assertContains(resp3, "SEGUNDA VIA")

    def test_impressao_conta_cliente(self):
        self.client.force_login(self.atendente)
        pedido = Pedido.objects.create(mesa=self.mesa)
        ItemPedido.objects.create(pedido=pedido, produto=self.produto_batata, quantidade=2)
        Pagamento.objects.create(pedido=pedido, forma="PIX", valor=Decimal("20.00"))

        url_conta = reverse("imprimir_conta", args=[pedido.pk])
        resp = self.client.get(url_conta)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Conferência de Mesa")
        self.assertContains(resp, "Balcão VIP")
        self.assertContains(resp, "Porção de Batata")
        self.assertContains(resp, "R$ 30,00")  # Saldo pendente: 50 - 20 = 30

    def test_painel_visao_geral_kpis(self):
        # Admin visualiza KPIs completos incluindo faturamento e pagamentos pendentes
        self.client.force_login(self.admin)
        resp_admin = self.client.get(reverse("inicio"))
        self.assertEqual(resp_admin.status_code, 200)
        self.assertTrue(resp_admin.context["is_admin"])
        self.assertIn("qtd_mesas_ocupadas", resp_admin.context)
        self.assertIn("qtd_pedidos_abertos", resp_admin.context)
        self.assertIn("faturamento_hoje", resp_admin.context)
        self.assertIn("total_pagamento_pendente", resp_admin.context)

        # Atendente não vê faturamento administrativo
        self.client.force_login(self.atendente)
        resp_atendente = self.client.get(reverse("inicio"))
        self.assertEqual(resp_atendente.status_code, 200)
        self.assertFalse(resp_atendente.context["is_admin"])

    def test_filtro_por_data_no_relatorio(self):
        self.client.force_login(self.admin)
        hoje = timezone.localdate()
        ontem = hoje - timezone.timedelta(days=1)

        pedido = Pedido.objects.create(mesa=self.mesa)
        # Pagamento de ontem
        pag_ontem = Pagamento.objects.create(pedido=pedido, forma="DINHEIRO", valor=Decimal("50.00"))
        Pagamento.objects.filter(pk=pag_ontem.pk).update(registrado_em=timezone.now() - timezone.timedelta(days=1))

        # Pagamento de hoje
        Pagamento.objects.create(pedido=pedido, forma="PIX", valor=Decimal("75.00"))

        # Consulta hoje
        resp_hoje = self.client.get(reverse("relatorio"))
        self.assertEqual(resp_hoje.status_code, 200)
        self.assertEqual(resp_hoje.context["recebido"], Decimal("75.00"))

        # Consulta ontem via parâmetro de data
        resp_ontem = self.client.get(reverse("relatorio"), {"data": ontem.strftime("%Y-%m-%d")})
        self.assertEqual(resp_ontem.status_code, 200)
        self.assertEqual(resp_ontem.context["recebido"], Decimal("50.00"))

    def test_categoria_produtos_criacao_e_vinculo(self):
        self.client.force_login(self.admin)
        # 1. Cria categoria Cerveja
        resp_cat = self.client.post(reverse("criar_categoria"), {
            "nome": "Cerveja",
            "ordem": 1,
        })
        self.assertRedirects(resp_cat, reverse("produtos"))
        cat_cerveja = CategoriaProduto.objects.get(nome="Cerveja")

        # 2. Cria Heineken e Brahma vinculados à categoria Cerveja
        resp_h = self.client.post(reverse("criar_produto"), {
            "nome": "Heineken 600ml",
            "preco": "15.00",
            "categoria": cat_cerveja.pk,
            "estoque": 24,
            "controlar_estoque": True,
            "ativo": True,
        })
        self.assertRedirects(resp_h, reverse("produtos"))

        resp_b = self.client.post(reverse("criar_produto"), {
            "nome": "Brahma Chopp 600ml",
            "preco": "11.00",
            "categoria": cat_cerveja.pk,
            "estoque": 30,
            "controlar_estoque": True,
            "ativo": True,
        })
        self.assertRedirects(resp_b, reverse("produtos"))

        self.assertEqual(cat_cerveja.produtos.count(), 2)

        # 3. Na tela de pedido_detalhe, os produtos e categorias são renderizados no catálogo
        pedido = Pedido.objects.create(mesa=self.mesa)
        resp_detalhe = self.client.get(reverse("pedido_detalhe", args=[pedido.pk]))
        self.assertEqual(resp_detalhe.status_code, 200)
        self.assertContains(resp_detalhe, "Cerveja")
        self.assertContains(resp_detalhe, "Heineken 600ml")
        self.assertContains(resp_detalhe, "Brahma Chopp 600ml")

    def test_relatorio_faturamento_semana_mes_ano_e_historico(self):
        self.client.force_login(self.admin)
        hoje = timezone.localdate()

        pedido = Pedido.objects.create(mesa=self.mesa)
        # Pagamento hoje
        Pagamento.objects.create(pedido=pedido, forma="PIX", valor=Decimal("100.00"))

        resp = self.client.get(reverse("relatorio"))
        self.assertEqual(resp.status_code, 200)

        # Deve conter faturamento semana, mês e ano
        self.assertGreaterEqual(resp.context["faturamento_semana"], Decimal("100.00"))
        self.assertGreaterEqual(resp.context["faturamento_mes"], Decimal("100.00"))
        self.assertGreaterEqual(resp.context["faturamento_ano"], Decimal("100.00"))
        self.assertTrue(len(resp.context["historico_dias"]) >= 1)

        # Atendente não pode ver o relatório financeiro
        self.client.force_login(self.atendente)
        resp_atend = self.client.get(reverse("relatorio"))
        self.assertEqual(resp_atend.status_code, 403)


