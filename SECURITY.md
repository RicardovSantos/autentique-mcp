# Segurança

## Modelo de ameaça (resumo)

Este servidor envia documentos para assinatura em nome do dono da conta Autentique. No modo real isso tem **valor jurídico e custo**. Por isso o padrão é sandbox e **todo envio, reenvio e cancelamento passa por prévia, código e confirmação**.

| Risco | Defesa |
|---|---|
| Acesso sem credencial | `MCP_SECRET` com no mínimo 24 caracteres: sem ele o servidor **recusa subir**. O endpoint só existe em `/<MCP_SECRET>/mcp`; qualquer outro caminho responde 404; `/health` devolve só status |
| Envio sem querer | `enviar_*`, `reenviar_link` e `preparar_cancelamento` só preparam; só `confirmar_envio` executa. Código de **uso único**, expira (padrão 15 min), cancelável. Coberto por testes |
| Envio real por engano | Sandbox é o padrão; toda prévia diz TESTE ou REAL; o modo vale o do momento do preparo. Teto diário de envios reais |
| Cancelamento por engano | Irreversível e marcado na prévia; mesmo fluxo de confirmação |
| SSRF por `url_pdf` | Só `https`; recusa endereços privados, loopback, link-local e reservados; não segue redirecionamento; limite de tamanho; confere o cabeçalho `%PDF` |
| Injeção no PDF do contrato | Título, texto e `MARCA` são escapados antes de virar HTML |
| Vazamento de dados pessoais em log | E-mail, CPF e WhatsApp são mascarados no log e na auditoria |
| Texto de terceiros virar instrução | Texto de contrato, nomes e respostas da API são tratados como dados |
| Container com privilégio demais | Roda como usuário sem privilégios (uid 10001) |

## O que **não** está coberto

- **A confirmação é uma convenção, não uma barreira técnica.** O servidor não sabe se uma pessoa aprovou a prévia: quem chama `confirmar_envio` com o código correto executa. A proteção depende de o cliente (o Claude) só confirmar após o OK explícito do usuário e de o `MCP_SECRET` estar protegido. Um agente induzido por texto malicioso (por exemplo, dentro de um contrato ou PDF) poderia tentar confirmar sozinho. Sandbox e teto diário limitam o estrago no modo real, mas não o eliminam.
- **`modo_teste(false)` pode ser chamado pelo próprio cliente MCP**, sem confirmação. Quem controla o cliente consegue sair do sandbox. Para impedir envio real de verdade, mantenha `AUTENTIQUE_SANDBOX=true` e não use o modo real neste servidor, ou use uma chave de API de uma conta que só tenha o que você aceita enviar.
- A verificação de endereço público do `url_pdf` resolve o DNS antes do download e o cliente HTTP resolve de novo na conexão. Um DNS malicioso poderia responder diferente nas duas consultas (*DNS rebinding*). Num ambiente sensível, restrinja a saída de rede do container.
- Os PDFs preparados ficam em `DATA_DIR` (SQLite) até o fim do fluxo, com o conteúdo do contrato em claro. Proteja o volume `/data`.
- O segredo vai na URL (`/<MCP_SECRET>/mcp`). Logs de proxy podem registrar a URL: trate-a como senha. Não há suporte a `Authorization: Bearer`.
- Não há TLS embutido nem limite de requisições de entrada: use proxy reverso. A Autentique limita a 60 requisições por minuto. O segredo é único, sem rotação automática (troque `MCP_SECRET` e reinicie).
- Veja também a seção "O que não foi validado contra a API real" no README.

## Desligar em emergência

Pare o serviço e revogue a chave de API no painel da Autentique.

## Reportar uma vulnerabilidade

Abra uma *security advisory* privada em **Security → Report a vulnerability** neste repositório. Não abra issue pública com detalhes de exploração.
