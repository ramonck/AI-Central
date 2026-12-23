[English](../README.md) | Português | [Español](README.es.md)

# AI Central

Uma página web privada para todas as suas IAs. Você descreve a tarefa, e o orquestrador manda para a IA mais econômica que dá conta dela.

Funciona com uma IA só ou com várias. Nenhuma é obrigatória.

```
Página web > servidor (fila, agenda, orquestrador) > seu computador: Claude Code, Codex (ChatGPT)
                                                   > APIs: OpenRouter, OpenAI, Gemini, Grok, outras
```

- **Servidor leve:** só Python, sem dependências. Usou cerca de 60 MB de memória nos testes.
- **Agenda:** tarefas diárias ou semanais, mostrando antes quais IAs vão trabalhar.
- **Revisão:** uma segunda IA pode conferir o resultado.
- **Idiomas:** inglês, português e espanhol.

## Como a IA é escolhida

Quem decide são regras fixas, então escolher não gasta tokens.

1. A tarefa recebe um nível: simples, médio ou difícil. Você também pode definir.
2. As IAs que você já paga, ou gratuitas, vêm primeiro.
3. As APIs pagas por uso ficam por último: quando nenhuma outra faz a tarefa, quando os limites acabam, quando nenhum computador liga em 60 minutos ou quando você marca como urgente.
4. Se uma IA não está disponível, a próxima assume. Se a tarefa é difícil demais para o modelo, ela sobe um nível.

| Nível | Claude | ChatGPT (Codex) | API |
|---|---|---|---|
| Simples | Haiku | esforço baixo | IA marcada como simples |
| Médio | Sonnet | esforço médio | IA marcada como média |
| Difícil | Opus | esforço alto | IA marcada como difícil |

O que cada IA pode fazer:

| | Texto e pesquisa | Ler projetos | Editar projetos |
|---|---|---|---|
| Claude Code | sim | sim | sim, em pastas com Git |
| Codex (ChatGPT) | sim | trechos, se compartilhado | não |
| API | sim, com o que o modelo já sabe | trechos, se compartilhado | não |

## Instalação

### 1. Servidor

Use Debian 11+ ou Ubuntu 22.04+ com 1 GB de memória, ou qualquer máquina que fique ligada.

```
git clone https://github.com/ramonck/AI-Central.git
cd AI-Central/server
sudo bash install.sh
```

Ele pede a senha da página web. Para escolher o fuso: `sudo CENTRAL_TZ=America/Sao_Paulo bash install.sh`

### 2. Acesso privado

Instale o [Tailscale](https://tailscale.com/download) no servidor e nos seus aparelhos, com a mesma conta. No servidor:

```
sudo tailscale up
sudo tailscale serve --bg --https=443 http://127.0.0.1:8788
```

Abra o endereço mostrado por `sudo tailscale serve status`. Depois desligue o Tailscale no celular: a página precisa parar de abrir. **Nunca publique a porta 8788 na internet.**

### 3. Conecte pelo menos uma IA

**Assinaturas (Claude ou ChatGPT), no seu computador:**

1. Instale o Python 3.9+ e o [Claude Code](https://claude.com/claude-code), o [Codex](https://developers.openai.com/codex) ou os dois. Entre na conta uma vez.
2. No servidor, rode `sudo ai-central token computer meu-pc`. O token aparece uma vez só.
3. Copie a pasta `computer` para fora dos seus projetos e copie `config.example.json` como `config.json`.
4. Preencha o endereço, o token e as pastas. No Windows, use `C:/Projetos/meu-site`.
5. Rode e deixe a janela aberta:

```
python3 worker.py     (Mac, Linux)
python worker.py      (Windows)
```

**APIs, sem precisar de computador.** No servidor:

```
sudo ai-central provider openrouter
sudo ai-central provider gemini
sudo ai-central provider my-ai https://example.com/v1/chat/completions
sudo ai-central cap 5
```

`openrouter`, `openai`, `gemini` e `grok` já vêm prontos. Outro serviço com endpoint de chat completions no estilo da OpenAI precisa do endereço. Depois, adicione os modelos na página web, com o nome exato do provedor.

O teto soma o custo que o provedor informa. O OpenRouter informa, outros podem não informar. Por isso, **defina sempre um limite de gasto também no provedor**.

### 4. Opcional: pedir por um assistente

Um assistente com suporte a MCP, como o Muse, pode mandar tarefas por você. A página web funciona sem ele. Isto publica só a porta 8787, protegida por token:

```
sudo ai-central token connector muse
sudo tailscale funnel --bg --https=8443 http://127.0.0.1:8787
```

Informe ao assistente `https://SEU-SERVIDOR.SUA-REDE.ts.net:8443/mcp` com autenticação Bearer. Digite o token só no campo seguro de credenciais, nunca no chat.

## Ajustes de cada projeto

No `config.json`, para cada projeto:

- `edit`: o Claude pode alterar arquivos. Só funciona em pastas com Git, para você poder desfazer. Faça um commit antes.
- `web`: o Claude pode pesquisar na web.
- `share`: outras IAs podem receber trechos dos arquivos. Esses trechos vão para a empresa dona da IA.

O servidor não consegue mudar essas permissões.

## Gastar menos tokens

- O Claude recebe um prompt curto, só as ferramentas necessárias e um mapa pequeno do projeto. Em um teste, o contexto inicial caiu de 97 mil para cerca de 12 mil caracteres.
- Ao continuar uma conversa, vão só o último pedido e a resposta encurtada.
- Tenha um `AGENTS.md` curto em cada projeto.
- Desligue o uso extra pago nas contas do Claude e do ChatGPT. Com ele ligado, elas podem cobrar em vez de avisar que o limite acabou.

## Segurança

- As IAs não têm terminal. O Claude fica dentro da pasta do projeto e não lê arquivos `.env`, `.pem` ou `.key`.
- Os logins do Claude e do ChatGPT ficam nos seus computadores. As chaves de API ficam no servidor, legíveis só pelo serviço e pelo root.
- Segredos em formatos comuns são removidos dos resultados e trechos. O filtro não pega tudo, então não guarde segredos nos projetos.
- Quem controlar o servidor pode ler as tarefas e criar outras, dentro dos limites de cada `config.json`.
- Perdeu um token? Crie de novo com o mesmo nome ou rode `sudo ai-central revoke NOME`.
- As tarefas são apagadas depois de 30 dias.

## Situação atual

Versão inicial. Foi testada em Linux com os programas reais do Claude Code e do Codex e respostas simuladas dos modelos. Falta testar Windows, Mac, Tailscale e contas reais. Imagens e vídeos ainda não são suportados.

Testes: `python3 -m unittest discover tests`
