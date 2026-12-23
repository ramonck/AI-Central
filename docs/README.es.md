[English](../README.md) | [Português](README.pt-BR.md) | Español

# Skynet

![Skynet](banner.png)

**[Mira la página de presentación de Skynet](https://ramonck.github.io/Skynet/?lang=es)**

Una página web privada para todas tus IA. Describes la tarea y el orquestador la envía a la IA más económica que puede hacerla bien.

Funciona con una sola IA o con varias. Ninguna es obligatoria.

## Instalación

**Pega una línea. Skynet hace el resto.** Sin servidor, clave de API ni administrador, y sin instalar nada antes.

**Mac:** presiona ⌘ y Espacio, escribe `Terminal` y presiona Enter. **Linux:** abre la terminal. Pega esto y presiona Enter:

```
curl -fsSL https://ramonck.github.io/Skynet/install.sh | sh
```

**Windows:** abre el menú Inicio, escribe `PowerShell` y presiona Enter. Pega esto y presiona Enter:

```
irm https://ramonck.github.io/Skynet/install.ps1 | iex
```

Después responde las preguntas y entra en las IA que ya usas: Claude, ChatGPT o Muse Code. Con una basta. La página de Skynet se abre sola, sin contraseña. **La próxima vez, solo abre el icono de Skynet.**

<details>
<summary><b>¿Prefieres un archivo de doble clic?</b></summary>

[Descargar para Mac](https://github.com/ramonck/Skynet/releases/latest/download/Skynet-Mac.zip) (descomprímelo y abre `Skynet.command`) · [Descargar para Windows](https://github.com/ramonck/Skynet/releases/latest/download/Skynet-Windows.cmd)

Hacen lo mismo que la línea. No están firmados, lo que es un registro de pago en Apple y Microsoft, así que el sistema avisa la primera vez:

- **Mac:** dice que Apple no pudo verificar el archivo. Cierra el aviso, abre Ajustes del Sistema > Privacidad y seguridad y haz clic en Abrir igualmente. La línea de arriba no da ese aviso.
- **Windows:** si aparece "Windows protegió su PC", haz clic en Más información y luego en Ejecutar de todas formas. El navegador también puede preguntar si quieres conservar el archivo.
</details>

<details>
<summary><b>Carpetas, actualización, desinstalación</b></summary>

- **Tus carpetas:** en la página, en Ajustes, "Añadir una carpeta de proyecto" abre una ventana para elegir la carpeta y qué pueden hacer las IA en ella.
- **Solo en esta computadora:** la página responde solo en `127.0.0.1`, al navegador abierto por el icono. Proyectos, historial y claves quedan en `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`). Copia esa carpeta para tener un respaldo.
- **Con la computadora encendida:** Skynet se inicia cuando entras y trabaja mientras está despierta. Para tareas a cualquier hora, o para el teléfono, usa [un servidor](#qué-necesita-el-servidor). Por ahora, los proyectos no pasan de uno a otro.
- **Actualizar:** pega la misma línea otra vez. Todo sigue ahí.
- **Desinstalar:** Mac y Linux: `~/.skynet-python/*/bin/python3 ~/.skynet/install.py uninstall`. Windows: `& (gi "$env:LOCALAPPDATA\SkynetPython\*\python.exe") "$env:LOCALAPPDATA\Skynet\install.py" uninstall`. Pregunta antes de borrar tus proyectos.
- Los videos de los canales también necesitan [ffmpeg](https://ffmpeg.org/download.html).
</details>

## En resumen

- **Servidor ligero:** solo Python, sin dependencias. En las pruebas usó 34 MB de memoria con una persona y 66 MB con 50 cuentas.
- **Archivos en el pedido:** fotos, PDF, Word, Excel, PowerPoint y texto, hasta 25 MB cada uno, con el botón, arrastrando o pegando, también en el teléfono. La IA recibe solo el texto que importa para el pedido, y las imágenes van solo a una IA que demostró que ve. Los archivos se cifran, son solo de quien los adjuntó y se borran con su tarea (30 días) o con la agenda que los usa.
- **Agenda:** tareas diarias o semanales, mostrando antes qué IA trabajarán.
- **Revisión:** una segunda IA puede comprobar el resultado.
- **Idiomas:** inglés, portugués y español.

## Crear de principio a fin

![Una creación, del análisis a la prueba de cada criterio, con respuestas inventadas](creation.png)

Di lo que quieres: una app, una animación, un dibujo, un documento o un cambio en un proyecto. Skynet hace el resto sin preguntar:

1. **Análisis:** compara enfoques, elige uno y mira el historial del proyecto para completar lo que no dijiste.
2. **Prototipo:** cuando ayuda, un boceto o un gemelo digital que simula la situación real. Lo que muestra entra en la especificación.
3. **Especificación y pruebas:** el alcance completo y los criterios que deciden si el resultado es correcto. Las pruebas se escriben antes del resultado.
4. **Creación y comprobación:** las páginas se abren en un navegador aislado y las pruebas se ejecutan de verdad. Los fallos vuelven para corregirse. Lo que el código no puede probar lo revisa una IA.

Solo pregunta cuando cualquier suposición haría inútil el resultado. "Listo y comprobado" significa que todos los criterios pasaron; si no, dice cuáles faltan. El límite de gasto y los permisos de las carpetas siempre se respetan.

Las pruebas se ejecutan en el navegador de una computadora conectada (Chrome, Edge o Chromium; `"browser": false` en `config.json` lo desactiva). Sin una, se ejecutan en la página de Skynet mientras la creación esté visible. Una creación hace unas 4 a 12 llamadas de IA.

## Mira a las IA trabajando

![Costos en vivo y la conversación entre las IA, con datos inventados](live.png)

La página muestra, en vivo, qué dice cada IA a las demás, en qué etapa está cada tarea, por qué una tarea espera, y el costo y los tokens de cada IA. La imagen usa datos inventados. Para verlo en tu máquina, sin ninguna cuenta: `python3 server/demo.py`.

**Solo aparece dinero para las IA de pago por uso**, como OpenRouter y otras claves de API. Los planes mensuales, como Claude y ChatGPT, muestran los tokens y, cuando Claude Code lo informa, qué parte de la cuota se usó. Nunca cuentan como gasto. Los proveedores cobran en dólares; la página en portugués muestra reales, convertidos con la cotización diaria de venta del Banco Central de Brasil (PTAX), sin impuestos de la tarjeta.

**Las suscripciones se usan por igual**, para que todas duren hasta que se renueven sus límites. La IA adecuada para la tarea va primero; entre las que pueden hacerla, empieza la que tiene más margen. Skynet lee los límites de cinco horas y semanales en Claude Code, Codex y Muse Code en tu computadora, sin gastar tokens. Una suscripción que no informa sus límites se compara por tokens, y la página lo marca como estimación. Cuando ninguna suscripción puede hacer la tarea, la toma una IA de pago por uso, dentro de tu límite. Si una IA falla o alcanza su límite antes de cambiar algún archivo, otra toma la tarea, como máximo dos veces. El equilibrio se puede desactivar en la página.

Cuando un proveedor no informa el costo, completa los precios al añadir la IA y la página muestra una estimación, marcada con ≈, que también cuenta para el límite. Sin precios aparece "costo no informado".

## Proyectos

![La barra lateral con los proyectos, en los temas claro y oscuro, con datos inventados](themes.png)

Los proyectos están a la izquierda: haz clic en uno para abrirlo, o en "Nuevo proyecto" para empezar otro. Cada uno tiene su repositorio, contexto, especificación e historial. El botón al pie de la barra cambia entre el tema claro y el oscuro. En "Ajustes" agregas, cambias, pruebas y quitas IA cuando quieras.

- **Encuentra el repositorio por ti:** conecta GitHub una vez y di lo que quieres. Skynet mantiene un índice de tus repositorios, hecho sin gastar tokens, recomienda el correcto o uno privado nuevo, y sigue después de un clic. Cuando una IA tiene que elegir, lee solo los nombres y una línea sobre cada repositorio ([reglas, en inglés](repositories.md)).
- **Empieza en GitHub:** pega la dirección de un repositorio privado o público, o elígelo de la lista después de conectar GitHub en la página. Los públicos se pueden leer sin conectar. Escribir la dirección en el pedido también basta: Skynet abre el proyecto sola y avisa cuando todavía falta conectar GitHub.
- **No hace falta una carpeta:** todas las IA reciben el código directamente de GitHub: el servidor elige los archivos que importan y los envía como texto. Claude Code, Codex y Muse Code siguen funcionando en tu computadora, pero no abren ninguna de sus carpetas. Los cambios van a una rama separada y a un pull request.
- **¿Repositorio grande?** Conecta su carpeta. Skynet reconoce que es el mismo repositorio, Claude busca en todos los archivos por sí solo, y los cambios se guardan en esa carpeta, después de sus pruebas. Directamente de GitHub, cada pedido lleva hasta 80.000 caracteres de código, y las pruebas del proyecto no se ejecutan.
- **Más de un repositorio:** si quieres, un proyecto lee hasta 5 más como contexto. Eliges cuál guarda los cambios, y los demás nunca se modifican. Si uno no se puede leer, el pedido se detiene y avisa.
- **Un ciclo con el repositorio:** cada pedido parte del pull request abierto o, después del merge, de la rama principal. Los cambios vuelven a él, y también los documentos y páginas que Skynet crea, en `docs/skynet/`, cuando el repositorio es privado.
- **Se une sola:** una IA revisa cada cambio, incluso de pedidos simples, y después Skynet hace el merge del pull request. No lo hace cuando fallan las pruebas del propio repositorio, cuando hay un conflicto, cuando el repositorio exige la revisión de una persona o cuando tú cambiaste el pull request. Si el repositorio no tiene pruebas, espera 10 minutos y solo cuenta la revisión de la IA. El historial del proyecto dice qué pasó. Para revisar todo tú, protege la rama principal en GitHub con una revisión obligatoria.
- **Cambia el nombre** de un proyecto junto a su título. El historial, la especificación y las programaciones se mantienen.
- **Clave de GitHub:** la página abre GitHub con los permisos ya completados (contenido, pull requests, leer el resultado de las pruebas y crear repositorios, pero no borrarlos). Elige "All repositories" para que Skynet pueda encontrar y crear repositorios, o solo los que quieras. La clave queda cifrada en el servidor y nunca va a una IA ni a una computadora.
- **Primero la especificación:** antes del primer cambio en los archivos, una IA escribe la especificación del proyecto, registra lo que supuso y sigue sola. Solo pregunta cuando el contexto y el historial no bastan. Puedes leer y cambiar la especificación cuando quieras.
- **Historial:** pedidos, respuestas, preguntas y cada versión de la especificación se guardan hasta que elimines el proyecto. Cada pedido nuevo lleva solo las partes que importan, elegidas sin gastar tokens.
- **Chat sin historial:** para cosas rápidas fuera de un proyecto. "Nuevo chat" lo borra todo, y 24 horas también. Para algo simple, tu IA de siempre es más rápida.

## Cómo se elige la IA

Deciden reglas fijas, así que elegir no gasta tokens.

1. La tarea recibe un nivel: simple, medio o difícil. También puedes indicarlo tú.
2. Las IA que ya pagas, o gratuitas, van primero.
3. Las API de pago por uso van al final: cuando ninguna otra puede hacerla, cuando se agotan los límites, cuando ninguna computadora se enciende en 60 minutos o cuando marcas la tarea como urgente.
4. Si una IA no está disponible, la siguiente toma su lugar. Si la tarea es demasiado difícil para el modelo, sube un nivel.

| Nivel | Claude | ChatGPT (Codex) | API |
|---|---|---|---|
| Simple | Haiku | esfuerzo bajo | IA marcada como simple |
| Medio | Sonnet | esfuerzo medio | IA marcada como media |
| Difícil | Opus | esfuerzo alto | IA marcada como difícil |

Qué puede hacer cada IA:

| | Texto e investigación | Leer proyectos | Editar proyectos |
|---|---|---|---|
| Claude Code | sí | sí | sí, en carpetas con Git |
| Codex (ChatGPT) | sí | fragmentos, si se comparte | sí, si se comparte, en carpetas con Git |
| Muse Code (Meta) | sí, sin búsqueda web | fragmentos, si se comparte | sí, si se comparte, en carpetas con Git |
| API | sí, con lo que el modelo ya sabe | fragmentos, si se comparte | sí, si se comparte, en carpetas con Git |

Los proyectos que vienen de GitHub no necesitan carpeta ni compartirse: todas leen fragmentos y editan por pull request.

## Optimizado para IA antes de todo

Una IA paga por todo lo que lee, así que un repositorio desordenado encarece todos los pedidos. Cuando entra el repositorio de un proyecto, Skynet lo mide con reglas simples, sin gastar tokens: archivo de contexto, índice, tamaño de los archivos y complejidad.

- **¿No está listo?** Optimizar es la primera tarea del proyecto, antes de cualquier pedido. Una IA escribe un `AGENTS.md` corto con el índice y, cuando es seguro, divide archivos grandes y funciones complejas.
- **Seguro quiere decir probado:** el código solo cambia de lugar en una carpeta conectada cuyas pruebas (`check`) pasan antes y después, ninguna función puede desaparecer y las pruebas no se pueden cambiar. Si no, solo se escribe el índice, y la página dice por qué. En los proyectos que trabajan directo en GitHub, el índice llega en un pull request.
- **El antes y el después** están en la página del proyecto, con lo que usó la optimización. "Deshacer" lo revierte todo durante 30 días, salvo que hayas cambiado las mismas líneas después.
- Los proyectos que ya tenías se miden gratis y solo se optimizan cuando envías el próximo pedido.

## Varias IA al mismo tiempo

- Un pedido grande se divide en partes con archivos separados. Las partes se ejecutan juntas, y una última tarea revisa el conjunto.
- Tu computadora hace hasta 3 tareas a la vez (`parallel` en `config.json`). Las IA por API también trabajan en paralelo.
- Cada tarea que cambia archivos trabaja en su propia copia del proyecto y trae de vuelta solo lo que cambió. Si alguien cambió las mismas líneas mientras tanto, empieza de nuevo desde los archivos actuales, en vez de sobrescribirlos.
- El costo de cada llamada de pago se reserva antes de empezar, para que las llamadas simultáneas no pasen juntas el límite del mes. La reserva es una estimación.
- Los proyectos con submódulos o Git LFS no se pueden copiar así: solo una tarea a la vez cambia los archivos, y su código no se reorganiza.

## Verificación de calidad

Skynet verifica el trabajo antes de entregarlo. El esfuerzo acompaña a la tarea:

| Tarea | Verificación |
|---|---|
| Cualquier cambio de archivos | Gratuita, en tu computadora: archivos que dejaron de ser válidos (Python y JSON) y las pruebas del proyecto, si defines `check` |
| Simple | Sin verificación por IA |
| Media | Una verificación corta por una IA barata, que se omite si las pruebas del proyecto pasaron |
| Difícil | Verificación por una IA media |

- Un problema devuelve el trabajo para corregirlo: una vez como máximo en tareas simples y medias, y dos en las difíciles. Si queda algún problema, la tarea lo avisa en vez de parecer lista.
- Los cambios escritos por API se verifican antes de tocar un archivo. Claude Code y Codex guardan primero, y la verificación lee lo que cambió.
- Con varias IA, otra verifica cuando no cuesta más. Con una sola, verifica su propio trabajo en una conversación nueva, lo que encuentra menos errores.
- Si falta algo esencial, Skynet busca primero en los trabajos anteriores del mismo proyecto, sin gastar tokens. Solo después la tarea muestra "Te necesita".
- La página muestra el costo de las verificaciones en cada tarea y en el mes.
- La verificación reduce errores. No garantiza que no haya ninguno.

## Si vienes de otra IA

Abre "Vengo de otra IA" en el menú lateral. No empiezas de cero:

- **Conversaciones:** pide a Claude o a ChatGPT la exportación de tus datos y elige el .zip en la página. Se lee en tu dispositivo, y solo las conversaciones que elijas van a tu servidor, cifradas, al historial de un proyecto. De las largas vienen el comienzo y el final. Hasta 300 por proyecto.
- **Sobre ti:** copia una pregunta lista, envíala a tu IA anterior y pega la respuesta. Cada pedido la lleva consigo, con cualquier IA. Hasta 3.000 caracteres, porque gasta tokens cada vez.
- **Irse es igual de fácil:** "Descargar todo", dentro del contexto de un proyecto, te da el contexto, la especificación y todo el historial en un archivo de texto.

## En el teléfono

Abre la página en el teléfono y añádela a la pantalla de inicio. Luego toca tu nombre y activa los avisos: Skynet te avisa cuando algo está listo, no funcionó, se publicó o te necesita, aunque la página esté cerrada. En iPhone y iPad solo funciona desde la pantalla de inicio (iOS 16.4 o posterior).

Por Apple, Google, Mozilla o Microsoft pasa una señal vacía. El teléfono pregunta entonces a tu servidor qué pasó; fuera de la red privada, solo dice que hay novedades.

## Varias personas

Un servidor atiende hasta 50 personas, y cada una tiene sus propias cosas.

- **Entrar:** la página pregunta quién eres. Quien instaló el servidor elige un nombre la primera vez, con la contraseña creada en la instalación. Por defecto la sesión termina con el navegador; "Solo yo uso este dispositivo" la mantiene 7 días.
- **Quién puede tener cuenta:** solo quien reciba una invitación de quien instaló el servidor. Haz clic en tu nombre y en "Invitar a alguien": el enlace sirve una vez, durante 7 días.
- **Lo que es tuyo:** proyectos, historial, claves de IA, acceso a GitHub, computadoras, asistentes, canales, idioma, gastos y tope. Cada persona tiene un archivo de base de datos separado. En la página, nadie ve ni usa lo tuyo, ni siquiera quien instaló el servidor.
- **Compartir un proyecto:** desactivado hasta que lo actives, en el propio proyecto, una persona a la vez. "Solo ver" muestra el contexto, la especificación y el historial. "Ver y hacer pedidos" también deja pedir: el pedido usa las IA y el tope de esa persona, y la respuesta entra en el historial del proyecto. Las personas invitadas no cambian archivos ni tu especificación.
- **El límite de eso:** quien controla la máquina como root puede leer todo en ella. Entra solo en el servidor de alguien de confianza. Los modelos gratuitos instalados en el propio servidor, como los de Ollama, los pueden usar todos.
- **Red privada:** cada persona necesita acceso al servidor por Tailscale. Comparte con ella solo esta máquina.
- **Contraseña olvidada:** `sudo skynet as NOMBRE password`. Los demás comandos también aceptan `as NOMBRE`; sin eso, son para quien instaló el servidor. `sudo skynet people` lista las cuentas.
- **Actualizar desde una versión anterior:** todo lo que ya existe queda para la primera persona, con la misma contraseña y los mismos tokens.

## Un servidor siempre encendido (opcional)

No lo necesitas para empezar. Un servidor sirve para tareas a cualquier hora, para el teléfono y para más de una computadora.

[Qué necesita](#qué-necesita-el-servidor) · [cómo encajan las partes](#cómo-encajan-las-partes) · [los pasos, con enlaces](#los-pasos)

### Qué necesita el servidor

Un servidor pequeño en la nube (VPS), un mini PC o una computadora vieja que quede encendida.

| | Mínimo | Bueno saber |
|---|---|---|
| Sistema | Debian 11+ o Ubuntu 22.04+, con systemd | El instalador usa `apt` y systemd |
| Procesador | 1 núcleo | Con 2 núcleos, los videos de los canales se hacen más rápido. No necesita tarjeta gráfica |
| Memoria | 1 GB | En reposo, Skynet usó 34 MB con una persona y 66 MB con 50 cuentas, y 79 MB con 49 de ellas haciendo tareas. Los textos, archivos y videos grandes se leen del disco por partes. Hacer un video sumó hasta 170 MB, uno a la vez. El servicio nunca pasa de 800 MB |
| Disco | 10 GB | Skynet ocupa menos de 1 MB. El resto es para el sistema, ffmpeg, el historial, los videos y las copias temporales de repositorios (hasta 400 MB cada una) |
| Programas | Python 3.9+ | Ya viene en estos sistemas. El instalador añade ffmpeg, que solo usan los canales |
| Red | Acceso a internet, de salida | Ningún puerto que abrir en el router o el firewall: Tailscale hace la conexión privada |

Las IA no se ejecutan en este servidor, por eso puede ser pequeño. La excepción es [Ollama](https://docs.ollama.com/linux) en la misma máquina: ahí la memoria depende del modelo elegido, en general 8 GB o más.

¿Solo quieres mirar? `python3 server/demo.py` abre la página con datos inventados en tu propia computadora, sin instalar nada más que Python.

### Cómo encajan las partes

```mermaid
flowchart TB
  assistant["Asistente MCP<br/>(opcional)"]
  subgraph devices["Tu teléfono y computadoras"]
    page["Página web"]
  end
  subgraph pc["Tu computadora (opcional)"]
    worker["Programa de Skynet"] --> clis["Claude Code, Codex,<br/>Muse Code"] --> folders["Carpetas de tus proyectos"]
  end
  subgraph server["Tu servidor"]
    web["Página y computadoras<br/>puerto 8788, privado"] --> core["Cola, agenda,<br/>orquestador"] --> db[("Historial<br/>cifrado")]
  end
  subgraph out["Servicios en internet"]
    apis["IA por API: DeepSeek,<br/>Qwen, Gemini, otras"]
    github["GitHub"]
    social["YouTube, Instagram,<br/>TikTok (canales)"]
  end
  page == "Tailscale" ==> web
  worker == "Tailscale: pide tareas" ==> web
  assistant -. "Funnel, puerto 8787, token" .-> core
  core -- "HTTPS" --> out
```

Las líneas gruesas son privadas, dentro de tu red Tailscale. Siempre es tu computadora la que llama al servidor, nunca al revés. La línea punteada solo existe si activas el asistente.

### Los pasos

| Paso | Dónde | Enlaces |
|---|---|---|
| 1. [Instalar el servidor](#1-servidor) y copiar la clave del historial | Servidor | [install.sh](../server/install.sh) |
| 2. [Abrir la página en privado](#2-acceso-privado) | Servidor, teléfono, computadora | [Descargar Tailscale](https://tailscale.com/download) · [tailscale serve](https://tailscale.com/docs/reference/tailscale-cli/serve) |
| 3. [Conectar al menos una IA](#3-conecta-al-menos-una-ia): una clave de API... | Página web | Claves: [DeepSeek](https://platform.deepseek.com/api_keys) · [Gemini](https://aistudio.google.com/apikey) · [OpenRouter](https://openrouter.ai/keys) |
| ...o una suscripción que ya pagas | Tu computadora | [Claude Code](https://code.claude.com/docs/en/quickstart) · [Codex](https://developers.openai.com/codex/quickstart?setup=cli) · [Muse Code](https://dev.meta.ai/docs/muse-code/subscriptions) · [Python](https://www.python.org/downloads/) · [install.py](../computer/install.py) |
| 4. [Empezar un proyecto](#proyectos) desde un repositorio de GitHub | Página web | [Tus repositorios](https://github.com/settings/repositories) |
| 5. Opcional: [canales que publican solos](#canales-que-publican-solos) | Página web | [Clave de Gemini](https://aistudio.google.com/apikey) |
| 6. Opcional: [pedir por un asistente](#4-opcional-pedir-por-un-asistente) | Servidor | [tailscale funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel) |
| 7. Opcional: [invitar a otras personas](#varias-personas) | Página web | [Compartir la máquina en Tailscale](https://login.tailscale.com/admin/machines) |
| 8. Opcional: [usarlo en el teléfono, con notificaciones](#en-el-teléfono) | Teléfono | [Tailscale para el teléfono](https://tailscale.com/download) |

### 1. Servidor

En una máquina que cumpla los [requisitos](#qué-necesita-el-servidor):

```
git clone https://github.com/ramonck/Skynet.git skynet
cd skynet/server
sudo bash install.sh
```

Pide la contraseña de la página web. Para elegir la zona horaria: `sudo SKYNET_TZ=America/Mexico_City bash install.sh`

**Después, guarda una copia de la clave del historial** en un gestor de contraseñas. Sin ella, nadie puede recuperar el historial de los proyectos: `sudo cat /etc/skynet/history.key`

### 2. Acceso privado

Instala [Tailscale](https://tailscale.com/download) en el servidor y en tus dispositivos, con la misma cuenta. En el servidor:

```
sudo tailscale up
sudo tailscale serve --bg --https=443 http://127.0.0.1:8788
```

Abre la dirección que muestra `sudo tailscale serve status`. Después apaga Tailscale en el teléfono: la página debe dejar de abrirse. **Nunca publiques el puerto 8788 en internet.**

### 3. Conecta al menos una IA

**Suscripciones (Claude, ChatGPT o Muse Code), en tu computadora:**

1. En esa computadora, pega [la misma línea](#instalación). Encuentra tu Skynet en tu red Tailscale. Para otra dirección, copia la línea de la página, en Ajustes, "Conectar una computadora".
2. Se abre la página de tu Skynet. Si su código es igual al de la ventana del instalador, haz clic en "Sí, conectar". No hay token que copiar.
3. Entra en tus suscripciones en el navegador. Muse Code debe usar su propia suscripción, que no es el plan de pago de la app Muse: con una clave de API cobraría por uso, así que Skynet no lo usa.
4. Elige la carpeta de un proyecto. Para añadir otras después, abre `install.py` en `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`) como en "Desinstalar" arriba, con `folders` en lugar de `uninstall`.

Después funciona sin ventana y se inicia solo cuando entras a la computadora. Los comandos `stop`, `start`, `status`, `log` y `uninstall` también funcionan.

Si antes usabas `worker.py` en una ventana abierta, ciérrala.

**API, sin necesidad de computadora.** Abre la página web: pide el servicio y la clave, comprueba la clave, muestra los modelos y prueba el elegido con una pregunta mínima.

DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenRouter, Muse (Meta), OpenAI, Gemini, Grok y Ollama (modelos gratuitos en la misma máquina) ya vienen listos. Qwen, Kimi, GLM y MiniMax tienen opciones separadas para cuentas en China. Cualquier otro servicio con endpoint de chat completions al estilo de OpenAI funciona con su dirección `https://`. Una dirección dentro de tu red solo se puede añadir en el servidor: `sudo skynet provider mi-ia http://127.0.0.1:1234/v1`

La página nunca vuelve a mostrar una clave guardada. El límite del mes, `sudo skynet cap 5`, suma el costo que informa el proveedor. OpenRouter lo informa; DeepSeek y otros pueden no hacerlo. Por eso, **define siempre un límite de gasto también en el proveedor**.

### 4. Opcional: pedir por un asistente

Un asistente compatible con MCP, como Muse, puede enviar tareas por ti. La página web funciona sin él. Esto publica solo el puerto 8787, protegido por un token:

```
sudo skynet token connector muse
sudo tailscale funnel --bg --https=8443 http://127.0.0.1:8787
```

Indica al asistente `https://TU-SERVIDOR.TU-RED.ts.net:8443/mcp` con autenticación Bearer. Escribe el token solo en su campo seguro de credenciales, nunca en el chat.

## Ajustes de cada proyecto

El instalador guarda el `config.json` en `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`). Después de cambiarlo, detén e inicia Skynet. Para cada proyecto:

- `edit`: las IA pueden cambiar archivos. Solo funciona en carpetas con Git, para poder deshacer. Haz un commit antes. Las IA que no son Claude también necesitan `share`.
- `web`: Claude puede buscar en la web.
- `share`: otras IA pueden recibir fragmentos de los archivos. Esos fragmentos van a la empresa dueña de la IA. Con `edit` también activo, pueden proponer cambios, que esta computadora comprueba y guarda.

- `check`: el comando que prueba el proyecto, como `npm test`. Se ejecuta en tu computadora después de cada cambio, con el acceso de tu usuario, así que también ejecuta código que una IA acaba de cambiar. No lo pongas si no quieres eso.

El servidor no puede cambiar estos permisos.

## Canales que publican solos

Cuenta la idea una vez: una historia inicial con personajes, un tema o un dibujo al día. Cada día Skynet escribe el guion, lo revisa, hace las imágenes, la voz y los subtítulos, revisa el resultado y publica, sin preguntar nada. Los personajes mantienen el mismo aspecto, y la historia puede continuar de una publicación a otra. Si una publicación no pasa la revisión, ese día no sale nada y la página dice el motivo. Empieza con **Probar sin publicar**.

![Un canal en la página, con datos inventados](channels.png)

Lo que necesitas:

- **Imágenes y voz:** una clave de Gemini con facturación activa, u otro servicio en el formato de OpenAI. Con los modelos sugeridos, un vídeo de 6 escenas cuesta unos US$ 0,22, más el texto si esa IA es de pago por uso. Uno al día son unos US$ 7 al mes, por encima del límite inicial de US$ 5: `sudo skynet cap 10`.
- **Una IA que vea imágenes** (opcional, recomendado): revisa las imágenes antes de publicar. Sin ella, salen sin revisar y la página avisa.
- **ffmpeg** en el servidor. `install.sh` lo instala.

| Red | Publica sola | Lo que exige |
|---|---|---|
| YouTube | sí, en público | una app gratuita de Google en modo Personal |
| Instagram | sí, en público | cuenta profesional, una app de Meta para tu propia cuenta y una dirección pública para los archivos |
| TikTok | no: el vídeo llega a tu app de TikTok y tú tocas para publicar | una app con la Content Posting API |

TikTok deja privadas las publicaciones de apps sin auditar, y sus reglas rechazan herramientas privadas hechas para las propias cuentas. Instagram descarga el archivo de tu servidor: `sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8789` publica solo el puerto 8789, que entrega únicamente los archivos en publicación, con nombres secretos.

Cada publicación lleva el aviso de contenido hecho con IA, en las redes cuya API lo tiene. YouTube acepta vídeos hechos con IA, pero no paga a canales que parecen producidos en masa o repetitivos, así que una idea original importa.

## Gastar menos tokens

- Claude recibe un prompt corto, solo las herramientas necesarias y un mapa pequeño del proyecto. En una prueba, el contexto inicial bajó de 97.000 a unos 12.000 caracteres.
- En proyectos de más de 100 KB, una IA más barata, cuando la hay, lee solo el mapa del proyecto e indica los archivos. La IA principal empieza por ellos.
- El razonamiento se limita por nivel: esfuerzo bajo, medio o alto.
- Dependencias, builds, registros, archivos de bloqueo y archivos minificados nunca se leen.
- Cada pedido lleva como máximo 3.000 caracteres del historial del proyecto. Al continuar una conversación, van el último pedido y la respuesta acortada.
- Ten un `AGENTS.md` corto en cada proyecto.
- Desactiva el uso extra de pago en tus cuentas de Claude y ChatGPT. Si está activo, pueden cobrar en lugar de avisar que se agotó el límite.

## Seguridad

- Las IA no tienen terminal. Solo el comando `check` que tú definas se ejecuta solo. Claude permanece en la carpeta del proyecto y no lee archivos `.env`, `.pem` ni `.key`.
- Muse Code funciona con todas sus herramientas desactivadas y sin permitir que Meta entrene con tu contenido.
- Los inicios de sesión de Claude, ChatGPT y Muse Code quedan en tus computadoras. Las claves de API quedan en el servidor, legibles solo por el servicio y root.
- Los secretos en formatos comunes se eliminan de los resultados y fragmentos. El filtro no detecta todo, así que no guardes secretos en los proyectos.
- Quien controle el servidor puede leer las tareas y crear otras, dentro de los límites de cada `config.json`.
- ¿Perdiste un token? Créalo de nuevo con el mismo nombre o ejecuta `sudo skynet revoke NOMBRE`.
- **Cifrado:** pedidos, respuestas, especificaciones, contexto e historial se cifran en la base de datos de cada persona (AES-256-GCM). La clave está en `/etc/skynet/history.key`, fuera de la carpeta de datos. **Guarda una copia en un gestor de contraseñas: sin ella, nadie puede recuperar el historial.**
- **Qué protege el cifrado:** quien consiga solo la base de datos, o una copia de ella, no puede leer los textos. No protege contra quien controle el servidor encendido o sepa la contraseña de la página, y las IA que usas reciben el texto en el que trabajan. La clave de GitHub también se cifra. Nombres de proyectos, fechas, costos y las claves de los proveedores de IA no.
- **Actualizar desde una versión anterior:** los textos existentes se cifran la primera vez que Skynet inicia. Las copias hechas antes siguen legibles, así que bórralas. Para volver atrás, `sudo skynet decrypt ARCHIVO` guarda una copia legible de la base de datos.
- Las tareas salen de la lista después de 30 días. El historial de un proyecto queda hasta que elimines el proyecto.

## Estado

Versión inicial. Las pruebas, incluido el instalador, corren en Windows, Mac y Linux con cada cambio, con una IA simulada. Los programas reales de Claude Code, Codex y Muse Code se probaron solo en Linux, con respuestas simuladas de los modelos. Los proveedores de API se probaron solo con un servicio simulado. Falta probar Tailscale, cuentas reales y reiniciar de verdad una computadora Windows o Mac.

Pruebas: `python3 -m unittest discover tests`
