[English](../README.md) | Português | [Español](README.es.md)

# Skynet

![Skynet](banner.png)

**[Veja a página de apresentação da Skynet](https://ramonck.github.io/Skynet/?lang=pt)**

Uma página web privada para todas as suas IAs. Você descreve a tarefa, e o orquestrador manda para a IA mais econômica que dá conta dela.

Funciona com uma IA só ou com várias. Nenhuma é obrigatória.

## Instalação

**Cole uma linha. A Skynet faz o resto.** Sem servidor, chave de API ou administrador, e sem instalar nada antes.

**Mac:** aperte ⌘ e Espaço, digite `Terminal` e aperte Enter. **Linux:** abra o terminal. Cole isto e aperte Enter:

```
curl -fsSL https://ramonck.github.io/Skynet/install.sh | sh
```

**Windows:** abra o menu Iniciar, digite `PowerShell` e aperte Enter. Cole isto e aperte Enter:

```
irm https://ramonck.github.io/Skynet/install.ps1 | iex
```

Depois responda às perguntas e entre nas IAs que você já usa: Claude, ChatGPT ou Muse Code. Uma já basta. A página do Skynet abre sozinha, sem senha. **Da próxima vez, é só abrir o ícone do Skynet.**

<details>
<summary><b>Prefere um arquivo de dois cliques?</b></summary>

[Baixar para Mac](https://github.com/ramonck/Skynet/releases/latest/download/Skynet-Mac.zip) (descompacte e abra `Skynet.command`) · [Baixar para Windows](https://github.com/ramonck/Skynet/releases/latest/download/Skynet-Windows.cmd)

Fazem o mesmo que a linha. Eles não são assinados, o que é um registro pago na Apple e na Microsoft, então o sistema avisa na primeira vez:

- **Mac:** ele diz que a Apple não conseguiu verificar o arquivo. Feche o aviso, abra Ajustes do Sistema > Privacidade e Segurança e clique em Abrir Mesmo Assim. A linha acima não gera esse aviso.
- **Windows:** se aparecer "O Windows protegeu o computador", clique em Mais informações e depois em Executar assim mesmo. O navegador também pode perguntar se você quer manter o arquivo.
</details>

<details>
<summary><b>Pastas, atualização, desinstalação</b></summary>

- **Suas pastas:** na página, em Configurações, "Adicionar uma pasta de projeto" abre uma janela para escolher a pasta e o que as IAs podem fazer nela.
- **Só neste computador:** a página responde só em `127.0.0.1`, para o navegador aberto pelo ícone. Projetos, histórico e chaves ficam em `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`). Copie essa pasta para ter um backup.
- **Com o computador ligado:** o Skynet inicia quando você entra no computador e trabalha enquanto ele está acordado. Para tarefas a qualquer hora, ou para o celular, use [um servidor](#o-que-o-servidor-precisa-ter). Por enquanto, os projetos não passam de um para o outro.
- **Atualizar:** cole a mesma linha de novo. Tudo continua lá.
- **Desinstalar:** Mac e Linux: `~/.skynet-python/*/bin/python3 ~/.skynet/install.py uninstall`. Windows: `& (gi "$env:LOCALAPPDATA\SkynetPython\*\python.exe") "$env:LOCALAPPDATA\Skynet\install.py" uninstall`. Ele pergunta antes de apagar seus projetos.
- Os vídeos dos canais também precisam do [ffmpeg](https://ffmpeg.org/download.html).
</details>

## Em resumo

- **Servidor leve:** só Python, sem dependências. Nos testes, usou 34 MB de memória com uma pessoa e 66 MB com 50 contas.
- **Arquivos no pedido:** fotos, PDF, Word, Excel, PowerPoint e texto, até 25 MB cada, pelo botão, arrastando ou colando, também no celular. A IA recebe só o texto que importa para o pedido, e imagens vão só para uma IA que provou que enxerga. Os arquivos ficam criptografados, são só de quem anexou e são apagados junto com a tarefa (30 dias) ou com o agendamento que os usa.
- **Agenda:** tarefas diárias ou semanais, mostrando antes quais IAs vão trabalhar.
- **Revisão:** uma segunda IA pode conferir o resultado.
- **Idiomas:** inglês, português e espanhol.

## Criar do início ao fim

![Uma criação, da análise à prova de cada critério, com respostas inventadas](creation.png)

Diga o que você quer: um app, uma animação, um desenho, um documento ou uma mudança em um projeto. A Skynet faz o resto sem perguntar:

1. **Análise:** compara abordagens, escolhe uma e olha o histórico do projeto para completar o que você não disse.
2. **Protótipo:** quando ajuda, um rascunho ou um gêmeo digital que simula a situação real. O que ele mostra entra na especificação.
3. **Especificação e testes:** o escopo completo e os critérios que decidem se o resultado está certo. Os testes são escritos antes do resultado.
4. **Criação e prova:** as páginas abrem em um navegador isolado e os testes rodam de verdade. Falhas voltam para correção. O que código não consegue provar é conferido por IA.

Ela só pergunta quando qualquer suposição deixaria o resultado inútil. "Pronto e comprovado" significa que todos os critérios passaram; se não, ela diz quais faltam. O teto de gasto e as permissões das pastas sempre valem.

Os testes rodam no navegador de um computador conectado (Chrome, Edge ou Chromium; `"browser": false` no `config.json` desliga). Sem um, rodam na página da Skynet enquanto a criação estiver visível. Uma criação faz cerca de 4 a 12 chamadas de IA.

## Veja as IAs trabalhando

![Custos ao vivo e a conversa entre as IAs, com dados inventados](live.png)

A página mostra, ao vivo, o que cada IA diz para a outra, em que etapa está cada tarefa, por que uma tarefa está esperando, e o custo e os tokens de cada IA. A imagem usa dados inventados. Para ver na sua máquina, sem nenhuma conta: `python3 server/demo.py`.

**Só aparece dinheiro para as IAs pagas por uso**, como o OpenRouter e outras chaves de API. As mensalidades, como Claude e ChatGPT, mostram os tokens e, quando o Claude Code informa, quanto da cota foi usado. Elas nunca entram no gasto. Os provedores cobram em dólar; a página em português mostra reais, convertidos pela cotação diária de venda do Banco Central (PTAX), sem o IOF e as taxas do cartão.

**As assinaturas são usadas por igual**, para que todas durem até os limites renovarem. A IA certa para a tarefa vem primeiro; entre as que dão conta, começa a que tem mais folga. O Skynet lê os limites de cinco horas e da semana no Claude Code, no Codex e no Muse Code do seu computador, sem gastar tokens. Uma assinatura que não informa os limites é comparada pelos tokens, e a página marca isso como estimativa. Quando nenhuma assinatura pode fazer a tarefa, uma IA paga por uso assume, dentro do seu teto. Se uma IA falhar ou atingir o limite antes de mudar algum arquivo, outra assume a tarefa, no máximo duas vezes. Dá para desligar o equilíbrio na página.

Quando um provedor não informa o custo, preencha os preços ao adicionar a IA e a página mostra uma estimativa, marcada com ≈, que também conta para o teto. Sem os preços, aparece "custo não informado".

## Projetos

![A barra lateral com os projetos, nos temas claro e escuro, com dados inventados](themes.png)

Os projetos ficam à esquerda: clique em um para abrir, ou em "Novo projeto" para começar outro. Cada um tem repositório, contexto, especificação e histórico próprios. O botão no pé da barra alterna entre o tema claro e o escuro. Em "Configurações" você adiciona, muda, testa e remove IAs quando quiser.

- **Acha o repositório para você:** conecte o GitHub uma vez e diga o que quer. A Skynet mantém um índice dos seus repositórios, feito sem gastar tokens, recomenda o certo ou um privado novo, e continua depois de um clique. Quando uma IA precisa escolher, ela lê só os nomes e uma linha sobre cada repositório ([regras, em inglês](repositories.md)).
- **Começa pelo GitHub:** cole o endereço de um repositório privado ou público, ou escolha na lista depois de conectar o GitHub na página. Os públicos podem ser lidos sem conectar. Escrever o endereço no pedido também basta: a Skynet abre o projeto sozinha e avisa quando ainda falta conectar o GitHub.
- **Não precisa de pasta:** todas as IAs recebem o código direto do GitHub: o servidor escolhe os arquivos que importam e envia como texto. O Claude Code, o Codex e o Muse Code continuam rodando no seu computador, mas não abrem nenhuma pasta dele. As mudanças vão para uma branch separada e um pull request.
- **Repositório grande?** Conecte a pasta dele. A Skynet reconhece que é o mesmo repositório, o Claude pesquisa todos os arquivos sozinho, e as mudanças são salvas nessa pasta, depois dos testes dela. Direto do GitHub, cada pedido leva até 80 mil caracteres de código, e os testes do projeto não rodam.
- **Mais de um repositório:** se quiser, um projeto lê até 5 outros como contexto. Você escolhe qual salva as mudanças, e os outros nunca são alterados. Se um deles não puder ser lido, o pedido para e avisa.
- **Um ciclo com o repositório:** cada pedido parte do pull request aberto ou, depois do merge, da branch principal. As mudanças voltam para ele, e também os documentos e páginas que a Skynet cria, em `docs/skynet/`, quando o repositório é privado.
- **Junta sozinha:** uma IA confere toda mudança, até de pedidos simples, e depois a Skynet faz o merge do pull request. Ela não faz quando os testes do próprio repositório falham, quando há conflito, quando o repositório exige a revisão de uma pessoa ou quando você mesmo mudou o pull request. Se o repositório não tem testes, ela espera 10 minutos e só a conferência da IA vale. O histórico do projeto diz o que aconteceu. Para revisar tudo você mesmo, proteja a branch principal no GitHub com revisão obrigatória.
- **Renomeie** um projeto ao lado do título. O histórico, a especificação e os agendamentos continuam.
- **Chave do GitHub:** a página abre o GitHub com as permissões já preenchidas (conteúdo, pull requests, ler o resultado dos testes e criar repositórios, mas não apagar). Escolha "All repositories" para a Skynet poder achar e criar repositórios, ou só os que quiser. A chave fica criptografada no servidor e nunca vai para uma IA nem para um computador.
- **Especificação primeiro:** antes da primeira mudança nos arquivos, uma IA escreve a especificação do projeto, registra o que supôs e segue sozinha. Ela só pergunta quando o contexto e o histórico não bastam. Você pode ler e mudar a especificação quando quiser.
- **Histórico:** pedidos, respostas, perguntas e cada versão da especificação ficam guardados até você apagar o projeto. Cada pedido novo leva só as partes que importam, escolhidas sem gastar tokens.
- **Chat sem histórico:** para coisas rápidas fora de um projeto. "Novo chat" apaga tudo, e 24 horas também. Para algo simples, a sua IA de sempre é mais rápida.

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
| Codex (ChatGPT) | sim | trechos, se compartilhado | sim, se compartilhado, em pastas com Git |
| Muse Code (Meta) | sim, sem pesquisa na web | trechos, se compartilhado | sim, se compartilhado, em pastas com Git |
| API | sim, com o que o modelo já sabe | trechos, se compartilhado | sim, se compartilhado, em pastas com Git |

Projetos que vêm do GitHub não precisam de pasta nem de compartilhamento: todas leem trechos e editam por pull request.

## Otimizado para IA antes de tudo

Uma IA paga por tudo o que lê, então um repositório bagunçado encarece todos os pedidos. Quando o repositório de um projeto entra, o Skynet mede com regras simples, sem gastar tokens: arquivo de contexto, índice, tamanho dos arquivos e complexidade.

- **Não está pronto?** Otimizar é a primeira tarefa do projeto, antes de qualquer pedido. Uma IA escreve um `AGENTS.md` curto com o índice e, quando é seguro, divide arquivos grandes e funções complexas.
- **Seguro quer dizer provado:** o código só muda de lugar em uma pasta conectada cujos testes (`check`) passam antes e depois, nenhuma função pode sumir e os testes não podem ser alterados. Fora disso, só o índice é escrito, e a página diz por quê. Nos projetos que trabalham direto no GitHub, o índice chega em um pull request.
- **O antes e o depois** ficam na página do projeto, com o que a otimização usou. "Desfazer" volta tudo por 30 dias, a não ser que você tenha mudado as mesmas linhas depois.
- Os projetos que você já tinha são medidos de graça e só são otimizados quando você envia o próximo pedido.

## Várias IAs ao mesmo tempo

- Um pedido grande é dividido em partes com arquivos separados. As partes rodam juntas, e uma última tarefa confere o conjunto.
- Seu computador faz até 3 tarefas ao mesmo tempo (`parallel` no `config.json`). As IAs por API também trabalham lado a lado.
- Cada tarefa que altera arquivos trabalha em uma cópia própria do projeto e traz de volta só o que mudou. Se alguém mudou as mesmas linhas nesse tempo, ela recomeça a partir dos arquivos atuais, em vez de apagar o trabalho do outro.
- O custo de cada chamada paga é reservado antes de começar, para que chamadas simultâneas não passem juntas do teto do mês. A reserva é uma estimativa.
- Projetos com submódulos ou Git LFS não podem ser copiados assim: só uma tarefa por vez altera os arquivos, e o código deles não é reorganizado.

## Verificação de qualidade

O Skynet verifica o trabalho antes de entregar. O esforço acompanha a tarefa:

| Tarefa | Verificação |
|---|---|
| Qualquer alteração de arquivo | Gratuita, no seu computador: arquivos que deixaram de ser válidos (Python e JSON) e os testes do projeto, quando `check` está definido |
| Simples | Sem verificação por IA |
| Média | Uma verificação curta por uma IA barata, dispensada quando os testes do projeto passaram |
| Difícil | Verificação por uma IA média |

- Um problema devolve o trabalho para correção: no máximo uma vez nas tarefas simples e médias, e duas nas difíceis. Se sobrar problema, a tarefa avisa em vez de parecer pronta.
- Alterações escritas por APIs são verificadas antes de tocar em qualquer arquivo. Claude Code e Codex salvam primeiro, e a verificação lê o que mudou.
- Com várias IAs, outra verifica quando isso não custa a mais. Com uma só, ela verifica o próprio trabalho em uma conversa nova, o que encontra menos erros.
- Se faltar algo essencial, o Skynet procura primeiro nos trabalhos anteriores do mesmo projeto, sem gastar tokens. Só depois a tarefa mostra "Precisa de você".
- A página mostra o custo das verificações em cada tarefa e no mês.
- A verificação reduz erros. Ela não garante que não haja nenhum.

## Vindo de outra IA

Abra "Vim de outra IA" no menu lateral. Você não começa do zero:

- **Conversas:** peça ao Claude ou ao ChatGPT a exportação dos seus dados e escolha o .zip na página. Ele é lido no seu aparelho, e só as conversas que você escolher vão para o seu servidor, criptografadas, no histórico de um projeto. Das longas vêm o começo e o fim. Até 300 por projeto.
- **Sobre você:** copie uma pergunta pronta, mande para sua IA antiga e cole a resposta. Todo pedido leva isso junto, com qualquer IA. Até 3.000 caracteres, porque gasta tokens a cada vez.
- **Sair é igualmente fácil:** "Baixar tudo", dentro do contexto de um projeto, entrega o contexto, a especificação e o histórico inteiro em um arquivo de texto.

## No celular

Abra a página no celular e adicione à tela de início. Depois toque no seu nome e ligue os avisos: o Skynet avisa quando algo ficou pronto, não deu certo, foi publicado ou precisa de você, mesmo com a página fechada. No iPhone e no iPad isso só funciona pela tela de início (iOS 16.4 ou mais novo).

Pela Apple, Google, Mozilla ou Microsoft passa um sinal vazio. O celular então pergunta ao seu servidor o que aconteceu; fora da rede privada, ele só diz que há novidades.

## Várias pessoas

Um servidor atende até 50 pessoas, e cada uma tem as próprias coisas.

- **Entrar:** a página pergunta quem é você. Quem instalou o servidor escolhe um nome na primeira entrada, com a senha criada na instalação. Por padrão a sessão termina com o navegador; "Só eu uso este aparelho" mantém por 7 dias.
- **Quem pode ter conta:** só quem for convidado por quem instalou o servidor. Clique no seu nome e em "Convidar alguém": o link vale uma vez, por 7 dias.
- **O que é seu:** projetos, histórico, chaves de IA, acesso ao GitHub, computadores, assistentes, canais, idioma, gastos e teto. Cada pessoa tem um arquivo de banco de dados separado. Pela página, ninguém vê nem usa o que é seu, nem quem instalou o servidor.
- **Compartilhar um projeto:** desligado até você ligar, no próprio projeto, uma pessoa por vez. "Só ver" mostra o contexto, a especificação e o histórico. "Ver e fazer pedidos" também deixa a pessoa pedir: o pedido usa as IAs e o teto dela, e a resposta entra no histórico do projeto. Quem é convidado não altera arquivos nem a sua especificação.
- **O limite disso:** quem controla a máquina como root consegue ler tudo nela. Só entre no servidor de alguém em quem você confia. Modelos gratuitos instalados no próprio servidor, como os do Ollama, podem ser usados por todos.
- **Rede privada:** cada pessoa precisa de acesso ao servidor pelo Tailscale. Compartilhe com ela só esta máquina.
- **Esqueceu a senha:** `sudo skynet as NOME password`. Os outros comandos também aceitam `as NOME`; sem isso, valem para quem instalou o servidor. `sudo skynet people` lista as contas.
- **Atualizar de uma versão antiga:** tudo o que já existe fica com a primeira pessoa, com a mesma senha e os mesmos tokens.

## Um servidor sempre ligado (opcional)

Você não precisa dele para começar. Um servidor serve para tarefas a qualquer hora, para o celular e para mais de um computador.

[O que ele precisa ter](#o-que-o-servidor-precisa-ter) · [como as partes se encaixam](#como-as-partes-se-encaixam) · [as etapas, com links](#as-etapas)

### O que o servidor precisa ter

Um servidor pequeno na nuvem (VPS), um mini PC ou um computador antigo que fique ligado.

| | Mínimo | Bom saber |
|---|---|---|
| Sistema | Debian 11+ ou Ubuntu 22.04+, com systemd | O instalador usa `apt` e systemd |
| Processador | 1 núcleo | Com 2 núcleos, os vídeos dos canais ficam prontos mais rápido. Não precisa de placa de vídeo |
| Memória | 1 GB | Parado, o Skynet usou 34 MB com uma pessoa e 66 MB com 50 contas, e 79 MB com 49 delas fazendo tarefas. Textos, arquivos e vídeos grandes são lidos do disco em partes. Montar um vídeo somou até 170 MB, um de cada vez. O serviço nunca passa de 800 MB |
| Disco | 10 GB | O Skynet ocupa menos de 1 MB. O resto é para o sistema, o ffmpeg, o histórico, os vídeos e as cópias temporárias de repositórios (até 400 MB cada) |
| Programas | Python 3.9+ | Já vem nesses sistemas. O instalador adiciona o ffmpeg, usado só pelos canais |
| Rede | Acesso à internet, de saída | Nenhuma porta para abrir no roteador ou no firewall: o Tailscale faz a conexão privada |

As IAs não rodam nesse servidor, por isso ele pode ser pequeno. A exceção é o [Ollama](https://docs.ollama.com/linux) na mesma máquina: aí quem define a memória é o modelo escolhido, em geral 8 GB ou mais.

Só quer dar uma olhada? `python3 server/demo.py` abre a página com dados inventados no seu próprio computador, sem instalar nada além do Python.

### Como as partes se encaixam

```mermaid
flowchart TB
  assistant["Assistente MCP<br/>(opcional)"]
  subgraph devices["Seu celular e computadores"]
    page["Página web"]
  end
  subgraph pc["Seu computador (opcional)"]
    worker["Programa do Skynet"] --> clis["Claude Code, Codex,<br/>Muse Code"] --> folders["Pastas dos seus projetos"]
  end
  subgraph server["Seu servidor"]
    web["Página e computadores<br/>porta 8788, privada"] --> core["Fila, agenda,<br/>orquestrador"] --> db[("Histórico<br/>criptografado")]
  end
  subgraph out["Serviços na internet"]
    apis["IAs por API: DeepSeek,<br/>Qwen, Gemini, outras"]
    github["GitHub"]
    social["YouTube, Instagram,<br/>TikTok (canais)"]
  end
  page == "Tailscale" ==> web
  worker == "Tailscale: pede tarefas" ==> web
  assistant -. "Funnel, porta 8787, token" .-> core
  core -- "HTTPS" --> out
```

As linhas grossas são privadas, dentro da sua rede Tailscale. É sempre o seu computador que chama o servidor, nunca o contrário. A linha pontilhada só existe se você ligar o assistente.

### As etapas

| Etapa | Onde | Links |
|---|---|---|
| 1. [Instalar o servidor](#1-servidor) e copiar a chave do histórico | Servidor | [install.sh](../server/install.sh) |
| 2. [Abrir a página de forma privada](#2-acesso-privado) | Servidor, celular, computador | [Baixar o Tailscale](https://tailscale.com/download) · [tailscale serve](https://tailscale.com/docs/reference/tailscale-cli/serve) |
| 3. [Conectar pelo menos uma IA](#3-conecte-pelo-menos-uma-ia): uma chave de API... | Página web | Chaves: [DeepSeek](https://platform.deepseek.com/api_keys) · [Gemini](https://aistudio.google.com/apikey) · [OpenRouter](https://openrouter.ai/keys) |
| ...ou uma assinatura que você já paga | Seu computador | [Claude Code](https://code.claude.com/docs/en/quickstart) · [Codex](https://developers.openai.com/codex/quickstart?setup=cli) · [Muse Code](https://dev.meta.ai/docs/muse-code/subscriptions) · [Python](https://www.python.org/downloads/) · [install.py](../computer/install.py) |
| 4. [Começar um projeto](#projetos) a partir de um repositório do GitHub | Página web | [Seus repositórios](https://github.com/settings/repositories) |
| 5. Opcional: [canais que publicam sozinhos](#canais-que-publicam-sozinhos) | Página web | [Chave do Gemini](https://aistudio.google.com/apikey) |
| 6. Opcional: [pedir por um assistente](#4-opcional-pedir-por-um-assistente) | Servidor | [tailscale funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel) |
| 7. Opcional: [convidar outras pessoas](#várias-pessoas) | Página web | [Compartilhar a máquina no Tailscale](https://login.tailscale.com/admin/machines) |
| 8. Opcional: [usar no celular, com notificações](#no-celular) | Celular | [Tailscale para o celular](https://tailscale.com/download) |

### 1. Servidor

Em uma máquina que atenda aos [requisitos](#o-que-o-servidor-precisa-ter):

```
git clone https://github.com/ramonck/Skynet.git skynet
cd skynet/server
sudo bash install.sh
```

Ele pede a senha da página web. Para escolher o fuso: `sudo SKYNET_TZ=America/Sao_Paulo bash install.sh`

**Depois, guarde uma cópia da chave do histórico** em um gerenciador de senhas. Sem ela, ninguém recupera o histórico dos projetos: `sudo cat /etc/skynet/history.key`

### 2. Acesso privado

Instale o [Tailscale](https://tailscale.com/download) no servidor e nos seus aparelhos, com a mesma conta. No servidor:

```
sudo tailscale up
sudo tailscale serve --bg --https=443 http://127.0.0.1:8788
```

Abra o endereço mostrado por `sudo tailscale serve status`. Depois desligue o Tailscale no celular: a página precisa parar de abrir. **Nunca publique a porta 8788 na internet.**

### 3. Conecte pelo menos uma IA

**Assinaturas (Claude, ChatGPT ou Muse Code), no seu computador:**

1. Nesse computador, cole [a mesma linha](#instalação). Ela encontra o seu Skynet na sua rede Tailscale. Para outro endereço, copie a linha da página, em Configurações, "Conectar um computador".
2. A página do seu Skynet abre. Se o código dela for igual ao da janela do instalador, clique em "Sim, conectar". Não há token para copiar.
3. Entre nas suas assinaturas pelo navegador. O Muse Code precisa usar a assinatura própria, que não é o plano pago do app Muse: com uma chave de API ele cobraria por uso, então o Skynet não o usa.
4. Escolha a pasta de um projeto. Para adicionar outras depois, abra o `install.py` em `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`) como em "Desinstalar" acima, com `folders` no lugar de `uninstall`.

Depois disso ele funciona sem janela e inicia sozinho quando você entra no computador. Os comandos `stop`, `start`, `status`, `log` e `uninstall` também funcionam.

Se antes você usava o `worker.py` em uma janela aberta, feche essa janela.

**APIs, sem precisar de computador.** Abra a página web: ela pede o serviço e a chave, confere a chave, mostra os modelos e testa o escolhido com uma pergunta mínima.

DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenRouter, Muse (Meta), OpenAI, Gemini, Grok e Ollama (modelos gratuitos na mesma máquina) já vêm prontos. Qwen, Kimi, GLM e MiniMax têm opções separadas para contas na China. Qualquer outro serviço com endpoint de chat completions no estilo da OpenAI funciona pelo endereço `https://`. Um endereço dentro da sua rede só pode ser adicionado no servidor: `sudo skynet provider minha-ia http://127.0.0.1:1234/v1`

A página nunca mostra de novo uma chave salva. O teto do mês, `sudo skynet cap 5`, soma o custo que o provedor informa. O OpenRouter informa; o DeepSeek e outros podem não informar. Por isso, **defina sempre um limite de gasto também no provedor**.

### 4. Opcional: pedir por um assistente

Um assistente com suporte a MCP, como o Muse, pode mandar tarefas por você. A página web funciona sem ele. Isto publica só a porta 8787, protegida por token:

```
sudo skynet token connector muse
sudo tailscale funnel --bg --https=8443 http://127.0.0.1:8787
```

Informe ao assistente `https://SEU-SERVIDOR.SUA-REDE.ts.net:8443/mcp` com autenticação Bearer. Digite o token só no campo seguro de credenciais, nunca no chat.

## Ajustes de cada projeto

O instalador guarda o `config.json` em `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`). Depois de mudar, pare e inicie o Skynet. Para cada projeto:

- `edit`: as IAs podem alterar arquivos. Só funciona em pastas com Git, para você poder desfazer. Faça um commit antes. IAs que não são o Claude também precisam de `share`.
- `web`: o Claude pode pesquisar na web.
- `share`: outras IAs podem receber trechos dos arquivos. Esses trechos vão para a empresa dona da IA. Com `edit` também ligado, elas podem propor alterações, que este computador confere e salva.

- `check`: o comando que testa o projeto, como `npm test`. Ele roda no seu computador depois de cada alteração, com o acesso do seu usuário, então também executa código que uma IA acabou de mudar. Não preencha se não quiser isso.

O servidor não consegue mudar essas permissões.

## Canais que publicam sozinhos

Conte a ideia uma vez: uma história inicial com personagens, um assunto ou um desenho por dia. Todo dia o Skynet escreve o roteiro, confere, faz as imagens, a voz e as legendas, confere o resultado e publica, sem perguntar nada. Os personagens mantêm a mesma aparência, e a história pode continuar de uma publicação para a outra. Se uma publicação não passar na conferência, nada sai naquele dia e a página diz o motivo. Comece com **Testar sem publicar**.

![Um canal na página, com dados inventados](channels.png)

O que você precisa:

- **Imagens e voz:** uma chave do Gemini com cobrança ativa, ou outro serviço no formato da OpenAI. Com os modelos sugeridos, um vídeo de 6 cenas custa cerca de US$ 0,22, mais o texto se essa IA for paga por uso. Um por dia dá cerca de US$ 7 por mês, acima do limite padrão de US$ 5: `sudo skynet cap 10`.
- **Uma IA que enxerga imagens** (opcional, recomendado): confere as imagens antes de publicar. Sem ela, as imagens saem sem conferência e a página avisa.
- **ffmpeg** no servidor. O `install.sh` instala.

| Rede | Publica sozinho | O que ela exige |
|---|---|---|
| YouTube | sim, em público | um app gratuito do Google no modo Pessoal |
| Instagram | sim, em público | conta profissional, um app da Meta para a sua própria conta e um endereço público para os arquivos |
| TikTok | não: o vídeo chega no seu aplicativo do TikTok e você toca para publicar | um app com a Content Posting API |

O TikTok deixa privadas as publicações de apps não auditados, e as regras dele recusam ferramentas particulares feitas para as próprias contas. O Instagram baixa o arquivo do seu servidor: `sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8789` publica só a porta 8789, que entrega apenas os arquivos em publicação, com nomes secretos.

Toda publicação leva o aviso de conteúdo feito com IA, nas redes cuja API tem esse aviso. O YouTube aceita vídeos feitos com IA, mas não paga canais que parecem produzidos em massa ou repetitivos, então uma ideia original faz diferença.

## Gastar menos tokens

- O Claude recebe um prompt curto, só as ferramentas necessárias e um mapa pequeno do projeto. Em um teste, o contexto inicial caiu de 97 mil para cerca de 12 mil caracteres.
- Em projetos com mais de 100 KB, uma IA mais barata, quando há uma, lê só o mapa do projeto e indica os arquivos. A IA principal começa por eles.
- O raciocínio é limitado pelo nível: esforço baixo, médio ou alto.
- Dependências, builds, logs, arquivos de lock e arquivos minificados nunca são lidos.
- Cada pedido leva no máximo 3.000 caracteres do histórico do projeto. Ao continuar uma conversa, vão o último pedido e a resposta encurtada.
- Tenha um `AGENTS.md` curto em cada projeto.
- Desligue o uso extra pago nas contas do Claude e do ChatGPT. Com ele ligado, elas podem cobrar em vez de avisar que o limite acabou.

## Segurança

- As IAs não têm terminal. Só o comando `check` que você definir roda sozinho. O Claude fica dentro da pasta do projeto e não lê arquivos `.env`, `.pem` ou `.key`.
- O Muse Code roda com todas as ferramentas desligadas e com a opção de a Meta treinar com o seu conteúdo desligada.
- Os logins do Claude, do ChatGPT e do Muse Code ficam nos seus computadores. As chaves de API ficam no servidor, legíveis só pelo serviço e pelo root.
- Segredos em formatos comuns são removidos dos resultados e trechos. O filtro não pega tudo, então não guarde segredos nos projetos.
- Quem controlar o servidor pode ler as tarefas e criar outras, dentro dos limites de cada `config.json`.
- Perdeu um token? Crie de novo com o mesmo nome ou rode `sudo skynet revoke NOME`.
- **Criptografia:** pedidos, respostas, especificações, contexto e histórico ficam criptografados no banco de dados de cada pessoa (AES-256-GCM). A chave fica em `/etc/skynet/history.key`, fora da pasta de dados. **Guarde uma cópia dela em um gerenciador de senhas: sem ela, ninguém recupera o histórico.**
- **O que a criptografia protege:** quem conseguir só o banco de dados, ou um backup dele, não lê os textos. Ela não protege contra quem controla o servidor ligado ou sabe a senha da página, e as IAs que você usa recebem o texto em que trabalham. A chave do GitHub também é criptografada. Nomes de projetos, datas, custos e as chaves dos provedores de IA não são.
- **Atualizar de uma versão antiga:** os textos existentes são criptografados na primeira vez que o Skynet inicia. Backups feitos antes continuam legíveis, então apague-os. Para voltar atrás, `sudo skynet decrypt ARQUIVO` salva uma cópia legível do banco de dados.
- As tarefas saem da lista depois de 30 dias. O histórico de um projeto fica até você apagar o projeto.

## Situação atual

Versão inicial. Os testes, incluindo o instalador, rodam em Windows, Mac e Linux a cada mudança, com uma IA simulada. Os programas reais do Claude Code, do Codex e do Muse Code foram testados só em Linux, com respostas simuladas dos modelos. Os provedores de API foram testados só com um serviço simulado. Falta testar Tailscale, contas reais e reiniciar de verdade um computador Windows ou Mac.

Testes: `python3 -m unittest discover tests`
