"""Shows the page with invented data, no accounts and no cost: python3 server/demo.py, then http://localhost:8790 (name: Ana, password: demo).

The queue, orchestrator, costs and page are the real ones. Only the answers, token counts and prices are invented.
"""
import os
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import api
import core
import costs
import creation
import demo_creation
import github
import people
import projects
import rates
import spec
from orchestrator import reassess
from routes import WebHandler
from tasks import create_task
from team import enable_ai, save_ai
from workers import next_task

folder = tempfile.TemporaryDirectory(prefix="skynet-demo-")
core.DB_PATH = Path(folder.name) / "demo.db"  # never the real database, nor its key
os.environ["SKYNET_KEY"] = str(Path(folder.name) / "demo.key")
PROJECT = "Loja de café"
PORT = int(os.environ.get("SKYNET_DEMO_PORT", 8790))
PACE = float(os.environ.get("SKYNET_DEMO_PACE", 1))
# request, first AI, answers in order: (text, input tokens, output tokens, seconds). None means the provider is down.
SCENES = [
    ("Resuma as avaliações dos clientes em três pontos", "simple", False, [
        ("1. Elogiam a entrega rápida.\n2. Pedem mais formas de pagamento.\n3. Reclamam da espera no atendimento de sábado.", 5200, 160, 5)]),
    ("Planeje a migração do site para o novo servidor", "hard", True, [
        ("1. Copiar os arquivos e o banco para o servidor novo.\n2. Testar com um endereço provisório.\n3. Trocar o DNS na madrugada de domingo.\n"
         "4. Manter o servidor antigo ligado por 7 dias.", 8300, 2400, 7),
        ("FIX\nFalta reduzir o TTL do DNS para 5 minutos um dia antes. Sem isso, parte dos clientes continua no servidor antigo por horas.", 3100, 220, 6),
        ("1. Copiar os arquivos e o banco para o servidor novo.\n2. Um dia antes, reduzir o TTL do DNS para 5 minutos.\n3. Testar com um endereço "
         "provisório.\n4. Trocar o DNS na madrugada de domingo.\n5. Manter o servidor antigo ligado por 7 dias.", 3400, 1100, 7),
        ("OK", 3200, 60, 4)]),
    ("Escreva o texto da página de preços, com três planos", "medium", True, [
        None,
        ("Básico, R$ 29: um site, suporte por e-mail.\nPro, R$ 79: cinco sites, suporte no mesmo dia, cópia diária.\nEmpresa, R$ 199: sites "
         "ilimitados, suporte por telefone, 99,9% no ar.\n\nEm todos: 14 dias grátis, sem cartão.", 3900, 1350, 8),
        ("OK\nDois cuidados: \"99,9% no ar\" é uma promessa, então confirme se o contrato garante isso. E diga se o preço é por mês. "
         "Os planos estão claros e fáceis de comparar.", 2700, 380, 14)]),
]
answers = []


def answer(name, *_):
    """Stands in for api.ask_api."""
    scene = answers.pop(0)
    time.sleep((scene[3] if scene else 2) * PACE)
    if not scene:
        raise api.Unavailable("api_limit", f"{name}: limit reached or too many requests.")
    ai = core.one("SELECT * FROM ais WHERE name=?", name)
    usage = {"prompt_tokens": scene[1], "completion_tokens": scene[2]}
    return (scene[0], *api.charge(name, usage, True, ai["price_in"], ai["price_out"]), False)


def create():
    """One creation from start to finish. Open the page: the tests run there, in your browser."""
    answers[:] = demo_creation.SCRIPT
    made = creation.start(demo_creation.REQUEST)
    core.sql("UPDATE creations SET urgent=1 WHERE id=?", made)  # do not wait for the computer that is off
    while core.one("SELECT 1 FROM creations WHERE id=? AND status='running'", made):
        creation.advance()
        api.work_api() or time.sleep(1)


def fake_files(_token, _name, _sha, folder, _beat):
    """Stands in for github.download."""
    folder.mkdir()
    (folder / "README.md").write_text("# Loja de café\nPreços, avaliações dos clientes e plano de migração do site.", "utf-8")
    return set(), set()


def play():
    with core.acting(1):
        create()
        perform()


def perform():
    for prompt, level, review, script in SCENES:
        answers[:] = script
        create_task(prompt, PROJECT, level=level, review=review, urgent=True)  # do not wait for the computer that is off
        while core.one("SELECT 1 FROM tasks WHERE status='queued' AND project!='loja'"):
            time.sleep(2 * PACE)
            reassess()
            spec.advance()
            github.work()
            api.work_api()


def main():
    core.open_db()
    for name in ("Claude", "ChatGPT"):
        enable_ai(name, name == "Claude")
    core.sql("INSERT INTO settings VALUES('demo','1')")
    rates.latest = {"brl": 5.6635, "date": "22/12/2026"}
    costs.record_usage("Claude", 84_200, 0)
    costs.record_quota("claude", {"five_hour": [0.42, time.time() + 9000], "seven_day": [0.71, time.time() + 4 * 86400]})
    people.start()
    people.rows("UPDATE people SET name='Ana', key='ana', password=?", f"00:{core.hash_password('demo', '00')}")
    core.sql("INSERT INTO providers(name,url,key) VALUES('demo','http://127.0.0.1:1/','')")
    save_ai("Qwen", "qwen-demo", ["text", "code"], "simple", 3, "demo", True, None, 0.2, 0.6)
    save_ai("DeepSeek", "deepseek-demo", ["text", "code"], "hard", 2, "demo", True, None, 0.4, 1.6)
    save_ai("Kimi", "kimi-demo", ["text", "research"], "medium", 1, "demo", True, None, 0.5, 2)
    core.sql("INSERT INTO vision VALUES('Kimi','kimi-demo',1),('DeepSeek','deepseek-demo',0),('Qwen','qwen-demo',0)")
    next_task("notebook", [{"name": "loja", "edit": True}], ["claude"])
    core.sql("UPDATE computers SET beat=1")  # this computer is off, so its task explains why it waits
    core.sql("UPDATE ais SET kinds='code' WHERE name='Claude'")
    github.look = lambda address: {"name": github.name_of(address), "private": True, "push": True}
    github.beginning = lambda *_: {"sha": "0", "branch": None, "main": "main"}
    github.download = fake_files
    shop = projects.create(PROJECT, "https://github.com/exemplo/loja-de-cafe", "Loja on-line de café especial. Público: iniciantes. Tom simples e direto.")
    spec.accept(shop, "# Objetivo\nVender café especial para quem está começando.\n\n# Requisitos\n- Comprar em até 3 passos\n- Aceitar Pix e cartão\n\n"
                       "# Critérios de aceite\n- A página abre em menos de 2 segundos\n- Toda compra gera um e-mail de confirmação")
    create_task("Corrija o botão de comprar na loja", project="loja", kind="code", edit=True)
    api.ask_api = answer
    server = ThreadingHTTPServer(("127.0.0.1", PORT), WebHandler)
    server.daemon_threads = True
    threading.Thread(target=play, daemon=True).start()
    print(f"Demo with invented data: http://localhost:{PORT} (name: Ana, password: demo). Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
