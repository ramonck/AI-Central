"""What the installer says: English, Portuguese, Spanish."""
import locale
import os

TEXT = {
    "menu": ("1 Start   2 Stop   3 Change settings or update   4 Show log   5 Uninstall   Enter Leave: ",
             "1 Iniciar   2 Parar   3 Mudar ajustes ou atualizar   4 Ver registro   5 Desinstalar   Enter Sair: ",
             "1 Iniciar   2 Parar   3 Cambiar ajustes o actualizar   4 Ver registro   5 Desinstalar   Enter Salir: "),
    "on": ("Skynet is running.", "O Skynet está funcionando.", "Skynet está funcionando."),
    "off": ("Skynet is stopped.", "O Skynet está parado.", "Skynet está detenido."),
    "none": ("Skynet is not installed.", "O Skynet não está instalado.", "Skynet no está instalado."),
    "server": ("Server address (https://...)", "Endereço do servidor (https://...)", "Dirección del servidor (https://...)"),
    "token": ("This computer's token (it stays hidden)", "Token deste computador (não aparece na tela)", "Token de esta computadora (no se muestra)"),
    "keep": ("Enter keeps the current one", "Enter mantém o atual", "Enter mantiene el actual"),
    "https": ("The address must start with https://", "O endereço precisa começar com https://", "La dirección debe empezar con https://"),
    "rejected": ("The server rejected this token.", "O servidor recusou este token.", "El servidor rechazó este token."),
    "unreachable": ("Could not reach the server. Is Tailscale on? Details: ", "Não consegui falar com o servidor. O Tailscale está ligado? Detalhes: ",
                    "No pude conectar con el servidor. ¿Está activo Tailscale? Detalles: "),
    "certificates": ("Python has no certificates yet. In Applications, open the Python folder and double-click Install Certificates.command.",
                     "O Python ainda não tem os certificados. Em Aplicativos, abra a pasta do Python e dê dois cliques em Install Certificates.command.",
                     "Python aún no tiene los certificados. En Aplicaciones, abre la carpeta de Python y haz doble clic en Install Certificates.command."),
    "again": ("Try again? (y/n) ", "Tentar de novo? (s/n) ", "¿Intentar de nuevo? (s/n) "),
    "projects": ("Projects: ", "Projetos: ", "Proyectos: "),
    "folder": ("Folder of a project to add (Enter to finish): ", "Pasta de um projeto para adicionar (Enter para terminar): ",
               "Carpeta de un proyecto para añadir (Enter para terminar): "),
    "bad_folder": ("Use an existing project folder, not your home folder or the whole disk.", "Use a pasta de um projeto que existe, não sua pasta pessoal nem o disco inteiro.",
                   "Usa la carpeta de un proyecto que exista, no tu carpeta personal ni el disco entero."),
    "edit": ("Can AIs change its files? Needs Git. (y/n) ", "As IAs podem alterar os arquivos? Precisa de Git. (s/n) ",
             "¿Las IA pueden cambiar sus archivos? Necesita Git. (s/n) "),
    "web": ("Can they search the web in it? (y/n) ", "Elas podem pesquisar na web nele? (s/n) ", "¿Pueden buscar en la web en él? (s/n) "),
    "share": ("Can AIs other than Claude work on it too? Excerpts go to their companies. (y/n) ",
              "Outras IAs, além do Claude, também podem trabalhar nele? Trechos vão para as empresas delas. (s/n) ",
              "¿Otras IA, además de Claude, también pueden trabajar en él? Se envían fragmentos a sus empresas. (s/n) "),
    "mac": ("macOS may ask if Python can open this folder. Allow it.", "O macOS pode perguntar se o Python pode abrir esta pasta. Permita.",
            "macOS puede preguntar si Python puede abrir esta carpeta. Permítelo."),
    "store": ("This Python came from the Microsoft Store, which hides the automatic start from Windows.\nRun: winget install Python.Python.3.13\nThen open a new window and try again.",
              "Este Python veio da Microsoft Store, que esconde do Windows o início automático.\nRode: winget install Python.Python.3.13\nDepois abra uma janela nova e tente de novo.",
              "Este Python vino de Microsoft Store, que oculta a Windows el inicio automático.\nEjecuta: winget install Python.Python.3.13\nLuego abre una ventana nueva e inténtalo de nuevo."),
    "installed": ("Installed. It starts by itself when you log in. You can close this window.", "Instalado. Ele inicia sozinho quando você entra no computador. Pode fechar esta janela.",
                  "Instalado. Se inicia solo cuando entras a la computadora. Puedes cerrar esta ventana."),
    "stopped": ("Stopped until you start it or log in again.", "Parado até você iniciar ou entrar de novo no computador.", "Detenido hasta que lo inicies o vuelvas a entrar."),
    "removed": ("Uninstalled, token included. On the server, also run: sudo skynet revoke COMPUTER-NAME",
                "Desinstalado, inclusive o token. No servidor, rode também: sudo skynet revoke NOME-DO-COMPUTADOR",
                "Desinstalado, incluido el token. En el servidor, ejecuta también: sudo skynet revoke NOMBRE-DE-LA-COMPUTADORA"),
    "stuck": ("It did not respond in time. See the log.", "Não respondeu a tempo. Veja o registro.", "No respondió a tiempo. Mira el registro."),
}


def language():
    code = (os.environ.get("LC_ALL") or os.environ.get("LANG") or locale.getlocale()[0] or "").lower()
    return 1 if code.startswith(("pt", "portug")) else 2 if code.startswith(("es", "span")) else 0


def say(key):
    return TEXT[key][language()]
