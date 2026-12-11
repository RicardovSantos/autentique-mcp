<p align="center"><img src="docs/images/banner.svg" alt="autentique-mcp" width="100%"></p>

<p align="center">
  <a href="https://github.com/RicardovSantos/autentique-mcp/actions/workflows/ci.yml"><img src="https://github.com/RicardovSantos/autentique-mcp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776ab" alt="Python 3.12">
  <img src="https://img.shields.io/badge/licen%C3%A7a-MIT-green" alt="MIT">
</p>

Servidor [MCP](https://modelcontextprotocol.io) que deixa o Claude (ou qualquer cliente MCP) mandar contratos e PDFs para **assinatura eletrônica na [Autentique](https://www.autentique.com.br)**, acompanhar quem assinou e baixar o documento assinado. **Todo envio, reenvio e cancelamento é preparado, mostrado e só então confirmado; o modo teste (sandbox) é o padrão.**

<p align="center"><img src="docs/images/fluxo-confirmacao.svg" alt="Prévia, código e confirmação antes de enviar" width="90%"></p>

> **Atenção:** documentos enviados no modo real têm valor jurídico e gastam crédito. Leia o [SECURITY.md](SECURITY.md) antes de desligar o sandbox.

```
Claude --(MCP)--> autentique-mcp --+--> Gotenberg   (HTML -> PDF A4 do contrato; opcional)
                                   +--> Autentique (GraphQL, Bearer, upload multipart)
```

## Por que eu fiz este MCP

| Problema | Solução |
|---|---|
| Enviar contrato para assinatura, acompanhar quem já assinou e baixar o documento assinado era tudo manual. | Envio em duas etapas, começando no sandbox, com teto diário de envios reais. |

## Regras embutidas

- **Envio sempre em duas etapas.** `enviar_contrato`, `enviar_pdf`, `reenviar_link` e `preparar_cancelamento` só **preparam**: devolvem prévia e código `EP-XXXXX`. A ação acontece apenas em `confirmar_envio(codigo)`, depois do OK explícito do usuário.
- Código de **uso único**, válido por 15 min (se o envio falhar na Autentique, prepare de novo).
- **Sandbox por padrão** (`AUTENTIQUE_SANDBOX=true`). Toda prévia diz **TESTE** ou **REAL**; o modo vale o de quando foi preparada.
- **Teto de envios reais por dia** (`LIMITE_ENVIOS_DIA`, padrão 20). Sandbox não conta.
- PDF por URL: só `https`, endereço público, sem seguir redirecionamentos, limite de tamanho e conferência do cabeçalho `%PDF`.
- O log (SQLite em `/data`) guarda e-mail, CPF e WhatsApp **mascarados**.
- Cancelar documento é **irreversível** e vem marcado assim na prévia.

## Ferramentas (11)

| Ferramenta | O que faz |
|---|---|
| `enviar_contrato` | Recebe `titulo` e `texto`, monta o PDF A4 no Gotenberg e **prepara** o envio. `forma_envio`: `link`, `email` ou `whatsapp` |
| `enviar_pdf` | Igual, para um PDF por URL https pública. Só prepara |
| `confirmar_envio` | Executa o preparado (envio, reenvio ou cancelamento). Com `link`, devolve o link de assinatura de cada signatário |
| `cancelar_envio` | Descarta um preparado |
| `status` | Quem assinou, quem falta, quem visualizou, recusas, datas |
| `listar` | Documentos recentes: `pendentes`, `assinados` ou `todos` (inclui testes) |
| `reenviar_link` | Prepara o reenvio a quem não assinou |
| `baixar_assinado` | URL do PDF assinado (ou do original) |
| `preparar_cancelamento` | Prepara a exclusão do documento (irreversível) |
| `modo_teste` | Liga/desliga o sandbox em memória até reiniciar |
| `status_do_servico` | Testa o token (`me`), mostra modo, envios do dia e configuração |

| forma_envio | Signatário enviado à Autentique | Resultado |
|---|---|---|
| `link` | `{name, action: SIGN}` | a Autentique devolve o link curto; você entrega ao signatário |
| `email` | `{email, action: SIGN}` | a Autentique manda o e-mail |
| `whatsapp` | `{phone: +55..., delivery_method: WHATSAPP}` | a Autentique manda no WhatsApp |

## Começando

```bash
git clone https://github.com/RicardovSantos/autentique-mcp
cd autentique-mcp
cp .env.example .env        # preencha (tabela abaixo)
docker compose up --build   # ou: pip install -r requirements.txt && uvicorn server:app --port 8000
```

Endpoint: `http://127.0.0.1:8000/<MCP_SECRET>/mcp`. Para expor na internet, coloque um proxy reverso com HTTPS. No Claude: *Configurações → Conectores → Adicionar conector personalizado*. **A URL com o segredo é a senha do MCP**: se vazar, troque `MCP_SECRET` e reinicie.

Primeiro uso: rode `status_do_servico` (deve dizer "Autentique ok" e "Modo atual: TESTE"), faça um `enviar_pdf` em sandbox, confirme, confira o link e o `status`. Só depois pense em `modo_teste(false)`.

### Variáveis de ambiente

| Variável | Obrigatória | Onde obter / para quê |
|---|---|---|
| `MCP_SECRET` | **sim** | Mínimo 24 caracteres (letras, números, `-`, `_`): `python -c "import secrets;print(secrets.token_urlsafe(32))"`. Sem ele o servidor não sobe |
| `AUTENTIQUE_TOKEN` | **sim** | Chave de API: [painel.autentique.com.br/perfil/api](https://painel.autentique.com.br/perfil/api). Guarde no painel de segredos do host, **nunca** no repositório |
| `AUTENTIQUE_SANDBOX` | não (`true`) | `true` = teste. Só `false` libera envio real |
| `GOTENBERG_URL` | só para `enviar_contrato` | Endereço de um [Gotenberg](https://gotenberg.dev) que gera o PDF. Sem ele, use `enviar_pdf` |
| `MARCA` | não | Texto no topo do PDF do contrato |
| `LIMITE_ENVIOS_DIA` / `VALIDADE_CODIGO_MIN` / `LIMITE_PDF_MB` | não | Padrões 20 / 15 / 20 |
| `USAR_GOOGLE_FONTS` | não (`false`) | Carrega fontes do Google Fonts no PDF (o Gotenberg precisa de internet) |
| `DATA_DIR` / `FUSO` / `PORT` | não | `/data`, `America/Sao_Paulo`, `8000` |

## Testes

```bash
pip install -r requirements.txt pytest
python -m pytest -q          # ou: python -m unittest discover -s tests
```

Os 21 testes rodam sem rede nem credencial (Autentique e Gotenberg simulados). Cobrem prévia sem envio, código de uso único e expiração, teto diário real, modo teste, bloqueio de URL não pública, ids maliciosos, mascaramento do log e caminho secreto. O CI roda testes e varredura de segredos (gitleaks).

## O que não foi validado contra a API real

Este código foi escrito a partir da [documentação](https://docs.autentique.com.br/api) da Autentique e testado com respostas simuladas. Vale conferir em sandbox, antes de confiar:

1. A posição do argumento `sandbox` na mutation `createDocument` (aqui vai como argumento da mutation; se a API reclamar, ajuste `_query_criar`).
2. O tipo exato dos campos `files { original signed }` (implementado como texto com URL).
3. `listar` e a busca por nome olham só os 60 documentos mais recentes.
4. E-mail e nome no mesmo signatário não são combinados; a mensagem personalizada só é documentada para e-mail.
5. **Cancelamento:** `deleteDocument` só move para a lixeira se alguém já assinou, e o documento pode continuar assinável. Bloquear via `deadline_at` **não está implementado**.
6. Reenvio por WhatsApp não está documentado; para quem foi por link o servidor gera um novo link.
7. Webhooks da Autentique não são registrados: o status é consultado sob demanda. O limite da API é de 60 requisições por minuto.

## Segurança e limitações

Veja [SECURITY.md](SECURITY.md).

## Licença

[MIT](LICENSE) · Ricardo Santos
