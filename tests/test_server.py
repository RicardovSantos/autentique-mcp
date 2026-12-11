import asyncio
import io
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.update(
    MCP_SECRET="a" * 32,
    AUTENTIQUE_TOKEN="tok-teste",
    AUTENTIQUE_SANDBOX="true",
    GOTENBERG_URL="http://gotenberg.teste:3000",
    LIMITE_ENVIOS_DIA="2",
    DATA_DIR=tempfile.mkdtemp(),
)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import server  # noqa: E402


def rodar(coro):
    return asyncio.run(coro)


PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n2 0 obj\n<< /Type /Pages >>\nendobj\n%%EOF"
TEXTO = "CONTRATO DE PRESTAÇÃO\n\n" + "Cláusula 1. Texto do contrato. " * 5


class Falso:
    def __init__(self, respostas=None):
        self.chamadas = []
        self.respostas = respostas or {}

    async def __call__(self, *a, **k):
        self.chamadas.append((a, k))
        chave = a[0]
        r = self.respostas.get(chave, {})
        if isinstance(r, Exception):
            raise r
        return r


class TestBase(unittest.TestCase):
    def setUp(self):
        server.init_sqlite()
        with server._sqlite() as c:
            c.execute("DELETE FROM pendentes")
            c.execute("DELETE FROM envios")
        server._sandbox = True


class TestMascaras(TestBase):
    def test_mascaras(self):
        self.assertEqual(server.mascarar_email("maria@exemplo.com"), "ma***@exemplo.com")
        self.assertEqual(server.mascarar_fone("+55 11 99999-8888"), "***8888")
        t = server.mascarar_texto("fulano@x.com 000.111.222-33 +55 11 99999-8888")
        self.assertNotIn("fulano", t)
        self.assertNotIn("000.111", t)
        self.assertNotIn("99999", t)


class TestSignatarios(TestBase):
    def test_link_email_whatsapp(self):
        self.assertEqual(server.montar_signatarios([{"nome": "Ana"}], "link"), [{"name": "Ana", "action": "SIGN"}])
        self.assertEqual(
            server.montar_signatarios([{"email": "a@b.com"}], "email"), [{"email": "a@b.com", "action": "SIGN"}]
        )
        w = server.montar_signatarios([{"whatsapp": "(11) 99999-8888"}], "whatsapp")[0]
        self.assertEqual(w["phone"], "+5511999998888")
        self.assertEqual(w["delivery_method"], "DELIVERY_METHOD_WHATSAPP")

    def test_validacoes(self):
        for lista, forma in (([{}], "link"), ([{"email": "x"}], "email"), ([{"whatsapp": "12"}], "whatsapp"), ([{"nome": "a"}], "sms")):
            with self.assertRaises(server.ErroAutentique):
                server.montar_signatarios(lista, forma)


class TestHtmlPdf(TestBase):
    def test_html_escapa_e_e_a4(self):
        h = server.montar_html_contrato("Contrato <x>", "CLÁUSULA 1\n\n<script>alert(1)</script>")
        self.assertNotIn("<script>", h)
        self.assertIn("size: A4", h)

    def test_marca_e_escapada(self):
        with mock.patch.object(server, "MARCA", "<b>Marca</b>"):
            h = server.montar_html_contrato("T", "texto")
        self.assertNotIn("<b>Marca</b>", h)
        self.assertIn("&lt;b&gt;Marca&lt;/b&gt;", h)

    def test_paginas_pdf_real_de_varias_paginas(self):
        from pypdf import PdfWriter

        w = PdfWriter()
        for _ in range(10):
            w.add_blank_page(width=595, height=842)
        buf = io.BytesIO()
        w.write(buf)
        self.assertEqual(server.contar_paginas(buf.getvalue()), 10)

    def test_paginas_nao_identificado_em_vez_de_chute(self):
        self.assertIsNone(server.contar_paginas(PDF))
        self.assertIsNone(server.contar_paginas(b"%PDF-lixo"))
        previa = server._bloco_previa("D", [{"nome": "Ana"}], "link", None, None, "EP-AAAAA")
        self.assertIn("Páginas: não identificado", previa)

    def test_recusa_url_nao_https_e_privada(self):
        with self.assertRaises(server.ErroAutentique):
            rodar(server.baixar_pdf("http://exemplo.com/a.pdf"))
        with self.assertRaises(server.ErroAutentique):
            rodar(server.baixar_pdf("https://127.0.0.1/a.pdf"))


class TestFluxo(TestBase):
    def preparar(self, **kw):
        with mock.patch.object(server, "gerar_pdf_gotenberg", mock.AsyncMock(return_value=PDF)):
            return rodar(server.enviar_contrato(**{
                "signatario_nome": "Ana", "titulo": "Contrato Exemplo", "texto": TEXTO, **kw}))

    def test_preparar_nao_envia_e_mostra_teste(self):
        gql = mock.AsyncMock()
        with mock.patch.object(server, "_gql", gql):
            r = self.preparar()
        gql.assert_not_called()
        self.assertIn("NADA FOI ENVIADO", r)
        self.assertIn("TESTE", r)
        self.assertRegex(r, r"EP-[0-9A-F]{5}")

    def test_texto_curto_e_recusado(self):
        gql = mock.AsyncMock()
        with mock.patch.object(server, "_gql", gql):
            r = self.preparar(texto="curto")
        gql.assert_not_called()
        self.assertIn("curto demais", r)

    def test_modo_real_aparece_na_previa(self):
        server._sandbox = False
        r = self.preparar()
        self.assertIn("REAL", r)

    def test_confirmar_usa_codigo_uma_vez_e_devolve_link(self):
        r = self.preparar()
        codigo = __import__("re").search(r"EP-[0-9A-F]{5}", r).group(0)
        resposta = {"createDocument": {"id": "doc123456", "name": "Contrato", "signatures": [
            {"public_id": "s1", "name": "Ana", "email": None, "link": {"short_link": "https://assina.ae/abc"}}]}}
        gql = mock.AsyncMock(return_value=resposta)
        with mock.patch.object(server, "_gql", gql):
            out = rodar(server.confirmar_envio(codigo))
            again = rodar(server.confirmar_envio(codigo))
        self.assertIn("https://assina.ae/abc", out)
        self.assertIn("sandbox: true", gql.call_args[0][0])
        self.assertEqual(gql.call_args[1]["pdf"][1], PDF)
        self.assertIn("já foi usado", again)

    def test_codigo_expira(self):
        r = self.preparar()
        codigo = __import__("re").search(r"EP-[0-9A-F]{5}", r).group(0)
        with server._sqlite() as c:
            c.execute("UPDATE pendentes SET criado_em = ?", (time.time() - 16 * 60,))
        self.assertIn("expirado", rodar(server.confirmar_envio(codigo)))

    def test_cancelar_envio_invalida(self):
        r = self.preparar()
        codigo = __import__("re").search(r"EP-[0-9A-F]{5}", r).group(0)
        rodar(server.cancelar_envio(codigo))
        self.assertIn("já foi usado", rodar(server.confirmar_envio(codigo)))

    def test_teto_diario_real(self):
        server._sandbox = False
        for i in range(2):
            server._registrar(f"x{i}", "criar", False, True, f"d{i}", "t")
        self.assertIn("Teto", self.preparar())
        server._sandbox = True
        self.assertNotIn("Teto", self.preparar())

    def test_id_malicioso_recusado(self):
        with self.assertRaises(server.ErroAutentique):
            server._so_id('x") { id } #')

    def test_cancelamento_so_executa_no_confirmar(self):
        doc = {"id": "doc123456", "name": "D", "signatures": [{"public_id": "s1", "signed": None}]}
        gql = mock.AsyncMock(side_effect=[{"document": doc}, {"deleteDocument": True}])
        with mock.patch.object(server, "_gql", gql):
            r = rodar(server.preparar_cancelamento("doc123456"))
            self.assertEqual(gql.call_count, 1)
            self.assertIn("IRREVERSÍVEL", r)
            codigo = __import__("re").search(r"EP-[0-9A-F]{5}", r).group(0)
            out = rodar(server.confirmar_envio(codigo))
        self.assertIn("excluído", out)

    def test_log_nao_guarda_dados_pessoais(self):
        server._registrar("c", "criar", True, True, "d", "envio para fulano@x.com cpf 000.111.222-33")
        with server._sqlite() as c:
            texto = c.execute("SELECT resumo FROM envios").fetchone()[0]
        self.assertNotIn("fulano", texto)
        self.assertNotIn("000.111", texto)


class TestFerramentas(TestBase):
    def test_ferramentas_registradas(self):
        nomes = {t.name for t in rodar(server.mcp.list_tools())}
        esperado = {"enviar_contrato", "enviar_pdf", "confirmar_envio", "cancelar_envio", "status", "listar",
                    "reenviar_link", "baixar_assinado", "preparar_cancelamento", "modo_teste", "status_do_servico"}
        self.assertEqual(esperado, nomes)

    def test_modo_teste_liga_desliga(self):
        rodar(server.modo_teste(False))
        self.assertFalse(server._sandbox)
        rodar(server.modo_teste(True))
        self.assertTrue(server._sandbox)

    def test_health_e_caminho_secreto(self):
        from starlette.testclient import TestClient

        c = TestClient(server.app)
        self.assertTrue(c.get("/health").json()["ok"])
        self.assertNotEqual(c.post("/mcp", json={}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
