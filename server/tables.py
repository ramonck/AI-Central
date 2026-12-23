"""The tables of a person's database. Private text also goes in core.SECRET."""
TABLES = """
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, prompt TEXT, context TEXT, edit INTEGER, computer TEXT,
  origin TEXT, status TEXT, stage TEXT DEFAULT 'do', executor TEXT, action TEXT, result TEXT, cancel INTEGER DEFAULT 0,
  created REAL, started REAL, finished REAL, beat REAL, kind TEXT, level TEXT, ai TEXT, pinned INTEGER,
  review INTEGER, reviewer TEXT, urgent INTEGER, schedule INTEGER, files TEXT, cost REAL DEFAULT 0, tokens INTEGER DEFAULT 0,
  live INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ais(name TEXT PRIMARY KEY, via TEXT, model TEXT, kinds TEXT, priority INTEGER,
  enabled INTEGER, level TEXT, provider TEXT, paid INTEGER, paused_until REAL DEFAULT 0,
  price_in REAL, price_out REAL);
CREATE TABLE IF NOT EXISTS providers(name TEXT PRIMARY KEY, url TEXT, key TEXT);
CREATE TABLE IF NOT EXISTS schedules(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, prompt TEXT, kind TEXT, level TEXT, ai TEXT, review INTEGER,
  edit INTEGER, computer TEXT, frequency TEXT, day TEXT, hour TEXT, enabled INTEGER, next REAL);
CREATE TABLE IF NOT EXISTS projects(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, repo TEXT, context TEXT, spec TEXT, version INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, task_id INTEGER, kind TEXT, author TEXT, text TEXT, created REAL);
CREATE TABLE IF NOT EXISTS catalog(name TEXT PRIMARY KEY, changed TEXT, known TEXT, private INTEGER, push INTEGER, about TEXT, gist TEXT, words TEXT);
CREATE TABLE IF NOT EXISTS github(login TEXT, token TEXT);
CREATE INDEX IF NOT EXISTS history_project ON history(project_id, id);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, key TEXT, place TEXT, kind TEXT, size INTEGER, chars INTEGER,
  pictures INTEGER, part INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS attached(file INTEGER, task INTEGER, schedule INTEGER, creation INTEGER);
CREATE INDEX IF NOT EXISTS attached_task ON attached(task);
CREATE TABLE IF NOT EXISTS vision(ai TEXT PRIMARY KEY, model TEXT, sees INTEGER);
CREATE TABLE IF NOT EXISTS tokens(name TEXT PRIMARY KEY, type TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS computers(name TEXT PRIMARY KEY, projects TEXT, vias TEXT, beat REAL);
CREATE TABLE IF NOT EXISTS chores(id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, project TEXT, what TEXT, tasks TEXT, tests INTEGER, sent REAL);
CREATE TABLE IF NOT EXISTS holds(id INTEGER PRIMARY KEY AUTOINCREMENT, dollars REAL, at REAL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS spending(month TEXT PRIMARY KEY, dollars REAL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER, at REAL, sender TEXT, receiver TEXT,
  type TEXT, text TEXT, model TEXT, tokens INTEGER, cost REAL, seconds REAL);
CREATE INDEX IF NOT EXISTS messages_task ON messages(task);
CREATE TABLE IF NOT EXISTS creations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, own INTEGER, title TEXT, request TEXT, question TEXT, asks INTEGER DEFAULT 0, urgent INTEGER,
  type TEXT, level TEXT, stage TEXT, status TEXT, task INTEGER, wait TEXT, tries INTEGER DEFAULT 0, rounds INTEGER DEFAULT 0, runs INTEGER DEFAULT 0,
  analysis TEXT, research_ask TEXT, research TEXT, prototype_ask TEXT, prototype TEXT, findings TEXT, spec TEXT, evals TEXT, tests TEXT, result TEXT,
  report TEXT, notes TEXT, verify TEXT, check_notes TEXT, author TEXT, cost REAL DEFAULT 0, tokens INTEGER DEFAULT 0, created REAL, updated REAL, finished REAL);
CREATE TABLE IF NOT EXISTS quotas(ai TEXT, span TEXT, used REAL, resets REAL, PRIMARY KEY(ai, span));
CREATE TABLE IF NOT EXISTS usage(day TEXT, ai TEXT, calls INTEGER, tokens INTEGER, cost REAL, unpriced INTEGER, PRIMARY KEY(day, ai));
CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, idea TEXT, story TEXT, style TEXT, characters TEXT,
  format TEXT, language TEXT, serial INTEGER, scenes INTEGER, kids INTEGER, frequency TEXT, day TEXT, hour TEXT, accounts TEXT,
  enabled INTEGER, next REAL, created REAL);
CREATE TABLE IF NOT EXISTS episodes(id INTEGER PRIMARY KEY AUTOINCREMENT, channel INTEGER, number INTEGER, trial INTEGER, due REAL,
  stage TEXT, task INTEGER, tries INTEGER DEFAULT 0, remakes INTEGER DEFAULT 0, retry REAL DEFAULT 0, script TEXT, notes TEXT, file TEXT,
  links TEXT, cost REAL DEFAULT 0, unseen INTEGER DEFAULT 0, problem TEXT, created REAL, finished REAL);
CREATE TABLE IF NOT EXISTS about(text TEXT);
CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT, address TEXT, added REAL);
CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT, who TEXT, name TEXT, keys TEXT, problem TEXT);
"""
COLUMNS = (  # added after the first version
    ("tasks", "cut INTEGER DEFAULT 0"), ("tasks", "gave_up TEXT"), ("quotas", "seen REAL"), ("tasks", "patch TEXT"), ("tasks", "live INTEGER DEFAULT 0"), ("tasks", "saved INTEGER DEFAULT 0"),
    # quality: verify is ok, fixed, auto (free checks only), doubt or NULL (not checked); rounds counts corrections
    ("tasks", "verify TEXT"), ("tasks", "notes TEXT"), ("tasks", "rounds INTEGER DEFAULT 0"), ("tasks", "recalled INTEGER DEFAULT 0"),
    ("tasks", "criteria TEXT"), ("tasks", "check_cost REAL DEFAULT 0"), ("tasks", "check_tokens INTEGER DEFAULT 0"),  # both also inside cost and tokens
    ("tasks", "project_id INTEGER"), ("tasks", "purpose TEXT"), ("tasks", "chat INTEGER DEFAULT 0"), ("tasks", "run TEXT"),
    # see parallel.py
    ("tasks", "grp INTEGER"), ("tasks", "part INTEGER"), ("tasks", "parts INTEGER"), ("tasks", "needs TEXT"), ("tasks", "rules TEXT"),
    ("projects", "prep TEXT"), ("projects", "ready TEXT"), ("projects", "measured REAL"), ("computers", "slots INTEGER DEFAULT 1"), ("computers", "can TEXT DEFAULT ''"),
    ("creations", "parts TEXT"), ("tasks", "pictures INTEGER DEFAULT 0"), ("tasks", "creation INTEGER"), ("tasks", "step TEXT"),  # a stage of a creation
    ("tasks", "shared INTEGER"), ("tasks", "delivered INTEGER DEFAULT 0"),  # a request in a project of another person
    ("projects", "push INTEGER DEFAULT 0"), ("projects", "pull INTEGER"),
    ("projects", "more TEXT"), ("projects", "due TEXT"), ("tasks", "refs TEXT"), ("tasks", "fetch INTEGER DEFAULT 0"), ("creations", "kept REAL"),  # see extras.py
    ("creations", "choice TEXT"), ("projects", "asked INTEGER DEFAULT 0"),  # see places.py
    ("ais", "price_in REAL"), ("ais", "price_out REAL"))
