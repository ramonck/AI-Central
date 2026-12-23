"""Shows the page with invented data, no accounts and no cost: python3 server/demo.py, then http://localhost:8790 (password: demo).

The queue, orchestrator, costs and page are the real ones. Only the answers, token counts and prices are invented.
"""
import os
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

folder = tempfile.TemporaryDirectory(prefix="skynet-demo-")
os.environ["CENTRAL_DB"] = str(Path(folder.name) / "demo.db")
import api  # noqa: E402
import costs  # noqa: E402
import core  # noqa: E402
from orchestrator import reassess  # noqa: E402
from routes import WebHandler  # noqa: E402
from tasks import create_task  # noqa: E402
from team import enable_ai, save_ai  # noqa: E402
from workers import next_task  # noqa: E402

PORT = int(os.environ.get("CENTRAL_DEMO_PORT", 8790))
PACE = float(os.environ.get("CENTRAL_DEMO_PACE", 1))
# request, first AI, answers in order: (text, input tokens, output tokens, seconds). None means the provider is down.
SCENES = [
    ("Resuma as avaliações dos clientes em três pontos", "simple", False, [
        ("1. Elogiam a entrega rápida.\n2. Pedem mais formas de pagamento.\n3. Reclamam da espera no atendimento de sábado.", 5200, 160, 5)]),
    ("Planeje a migração do site para o novo servidor", "hard", True, [
        ("1. Copiar os arquivos e o banco para o servidor novo.\n2. Testar com um endereço provisório.\n3. Trocar o DNS na madrugada de domingo.\n"
         "4. Manter o servidor antigo ligado por 7 dias.", 8300, 2400, 7),
        ("Falta um passo: reduzir o TTL do DNS para 5 minutos um dia antes. Sem isso, parte dos clientes continua no servidor antigo por horas. "
         "O resto está correto.", 6100, 420, 6)]),
    ("Escreva o texto da página de preços, com três planos", "medium", True, [
        None,
        ("Básico, R$ 29: um site, suporte por e-mail.\nPro, R$ 79: cinco sites, suporte no mesmo dia, cópia diária.\nEmpresa, R$ 199: sites "
         "ilimitados, suporte por telefone, 99,9% no ar.\n\nEm todos: 14 dias grátis, sem cartão.", 3900, 1350, 8),
        ("Dois ajustes: \"99,9% no ar\" é uma promessa, então confirme se o contrato garante isso. E diga se o preço é por mês. "
         "Os planos estão claros e fáceis de comparar.", 2700, 380, 14)]),
]
answers = []


def answer(name, prompt):
    """Stands in for api.ask_api."""
    scene = answers.pop(0)
    time.sleep((scene[3] if scene else 2) * PACE)
    if not scene:
        raise api.Unavailable("api", f"{name}: limit reached or too many requests.")
    ai = core.one("SELECT * FROM ais WHERE name=?", name)
    cost, tokens = costs.price(ai, {"prompt_tokens": scene[1], "completion_tokens": scene[2]})
    core.sql("INSERT INTO spending VALUES(?,?) ON CONFLICT(month) DO UPDATE SET dollars=dollars+excluded.dollars", costs.month(), cost or 0)
    costs.record_usage(name, tokens, cost)
    return scene[0], cost, tokens


def play():
    for prompt, level, review, script in SCENES:
        answers[:] = script
        create_task(prompt, level=level, review=review, urgent=True)  # do not wait for the computer that is off
        while core.one("SELECT 1 FROM tasks WHERE status='queued' AND project IS NULL"):
            time.sleep(2 * PACE)
            reassess()
            api.work_api()


def main():
    core.open_db()
    for name in ("Claude", "ChatGPT"):
        enable_ai(name, name == "Claude")
    core.sql("INSERT INTO settings VALUES('demo','1')")
    salt = "00" * 16
    core.sql("INSERT INTO settings VALUES('password',?)", f"{salt}:{core.hash_password('demo', salt)}")
    core.sql("INSERT INTO providers(name,url,key) VALUES('demo','http://127.0.0.1:1/','')")
    save_ai("Qwen", "qwen-demo", ["text", "code"], "simple", 3, "demo", True, 0.2, 0.6)
    save_ai("DeepSeek", "deepseek-demo", ["text", "code"], "hard", 2, "demo", True, 0.4, 1.6)
    save_ai("Kimi", "kimi-demo", ["text", "research"], "medium", 1, "demo", True, 0.5, 2)
    next_task("notebook", [{"name": "loja", "edit": True}], ["claude"])
    core.sql("UPDATE computers SET beat=1")  # this computer is off, so its task explains why it waits
    core.sql("UPDATE ais SET kinds='code' WHERE name='Claude'")
    create_task("Corrija o botão de comprar na loja", project="loja", kind="code", edit=True)
    api.ask_api = answer
    server = ThreadingHTTPServer(("127.0.0.1", PORT), WebHandler)
    server.daemon_threads = True
    threading.Thread(target=play, daemon=True).start()
    print(f"Demo with invented data: http://localhost:{PORT} (password: demo). Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
