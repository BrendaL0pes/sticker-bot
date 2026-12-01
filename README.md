# sticker-bot

[![Translate README](https://img.shields.io/badge/Translate-English-blue?logo=googletranslate)](https://translate.google.com/translate?sl=pt&tl=en&u=https%3A%2F%2Fgithub.com%2FBrendaL0pes%2Fsticker-bot%2Fblob%2Fmain%2FREADME.md)

Bot FastAPI para WhatsApp Cloud API. Recebe imagens e vídeos, remove o fundo de
imagens estáticas com `rembg`, converte GIFs/vídeos curtos em WebP animado com
FFmpeg e envia a figurinha de volta. A legenda `!texto sua frase` adiciona texto
à figurinha.

## Pré-requisitos

- Python e o ambiente virtual deste projeto.
- FFmpeg **e FFprobe** instalados e acessíveis pelo `PATH`.
- `cloudflared` para expor o servidor local durante os testes com a Meta.
- Credenciais da WhatsApp Cloud API.

Confira os executáveis:

```powershell
ffmpeg -version
ffprobe -version
& "C:\DEV\cloudflared\cloudflared.exe.exe" --version
```

O nome do executável `cloudflared.exe.exe` corresponde ao arquivo fornecido em
`C:\DEV\cloudflared`.

## Instalação e configuração

No PowerShell, a partir da pasta do projeto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Preencha o `.env` localmente, sem enviar os valores secretos pelo chat:

- `VERIFY_TOKEN`: texto definido por você e repetido na configuração do webhook
  da Meta.
- `APP_SECRET`: App Secret em Meta App Dashboard > Configurações do app > Básico.
- `WHATSAPP_TOKEN`: token de acesso da WhatsApp Cloud API.
- `PHONE_NUMBER_ID`: ID do número de telefone no WhatsApp Manager.
- `GRAPH_API_VERSION`: versão atual da Graph API habilitada para o app.
- `FFMPEG_PATH`: `ffmpeg` se estiver no `PATH`; caso contrário, caminho completo
  para `ffmpeg.exe`. `ffprobe.exe` deve estar na mesma pasta.
- Mantenha `LOG_PAYLOADS=false` fora de depuração local; payloads contêm dados
  pessoais.

O primeiro processamento com `rembg` pode baixar um modelo de IA e levar mais
tempo. Faça esse teste antes de depender do bot.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes automatizados simulam a API da Meta e não enviam mensagens reais.

## Iniciar o bot e o túnel

Abra dois terminais na pasta do projeto.

Terminal 1 — servidor:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Se a porta 8000 já estiver ocupada, use 8001 no comando e também no comando do
túnel abaixo.

Confirme localmente em `http://127.0.0.1:8000/health`; deve responder
`{"status":"ok"}`.

Terminal 2 — Quick Tunnel:

```powershell
& "C:\DEV\cloudflared\cloudflared.exe.exe" tunnel --url http://127.0.0.1:8000
```

Deixe os dois terminais abertos. Copie a URL HTTPS `trycloudflare.com` que o
`cloudflared` mostrar. Essa URL temporária pode mudar quando o túnel reiniciar.

## Cadastrar o webhook na Meta

No painel do app, em Webhooks para WhatsApp:

1. URL de callback: `<URL HTTPS do túnel>/webhook`.
2. Token de verificação: o mesmo valor de `VERIFY_TOKEN` no `.env`.
3. Verifique e salve a URL.
4. Assine o campo `messages`.

Quando a Meta validar o callback, o terminal do servidor deve registrar um
`GET /webhook` com status 200. O evento de status da mensagem `hello_world` pode
ser usado para confirmar que os callbacks estão chegando.

## Usar as figurinhas

- Envie uma imagem para o número de teste: o bot tenta remover o fundo e responde
  com WebP estático.
- Envie um GIF ou vídeo com até 10 segundos: o bot converte para WebP animado,
  reduzindo quadros, resolução e qualidade, se necessário, para ficar abaixo de
  500 KB.
- Para inserir texto, envie a imagem/GIF/vídeo com a legenda
  `!texto sua frase`, por exemplo `!texto bom dia`.
- O processamento é limitado a arquivos de entrada de 20 MB e texto de até 200
  caracteres. O texto isolado `!texto` explica como usá-lo com uma mídia.

O bot não remove o fundo de cada quadro de uma animação; a remoção de fundo é
aplicada às imagens estáticas. O Quick Tunnel serve para desenvolvimento e
testes, não como hospedagem permanente.

## Limitações antes de produção

O webhook usa `BackgroundTasks` do FastAPI, que não é uma fila persistente. Um
reinício do processo pode perder uma tarefa pendente; use uma fila durável e
idempotência persistente antes de operar com volume ou em produção. A Cloud API
também exige credenciais válidas e pode impor políticas/janelas de atendimento
para mensagens enviadas pelo bot.

Se nada chegar, confira se o servidor e o `cloudflared` continuam ativos, se a
URL atual do túnel está cadastrada, se `messages` está assinado e se a assinatura
e os tokens do `.env` correspondem à configuração da Meta. Veja os logs dos dois
terminais; não compartilhe o `.env` ou tokens em mensagens.
