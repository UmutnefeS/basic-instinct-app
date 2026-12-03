"""On-demand embedded Hermes: runs the real Hermes agent (skills, terminal, cron tools) inside
this container as a short-lived subprocess, one job at a time, with a memory guard.

Free tier is 512 MB and Basic itself needs ~110 MB, so Hermes is never kept running:
each job starts it, collects the answer and kills every Hermes process afterwards.
"""
import os
import shutil
import subprocess
import threading
import time

import psutil

HOME = os.environ.get("HERMES_EMBED_HOME", "/tmp/hermes-home")
MODEL = os.environ.get("HERMES_EMBED_MODEL", "deepseek-v4.1-flash-free")
BASE = os.environ.get("HERMES_EMBED_BASE_URL", "https://100milionseek.top/v1")
MEM_LIMIT_MB = int(os.environ.get("HERMES_EMBED_MEM_LIMIT_MB", "440"))  # kill job above this container RSS
TIMEOUT = int(os.environ.get("HERMES_EMBED_TIMEOUT", "240"))
_LOCK = threading.Lock()

SOUL = (
    "Sen Basic Instinct'in içinde çalışan Hermes ajanısın. Kullanıcıya her zaman Türkçe, kısa ve net cevap ver.\n"
    "Kurallar: Önce skills_list ile elindeki skill'lere bak, uygun skill varsa onu kullan (skill_view). "
    "Araçlar baştan elinde; 'araç yok' deme, önce dene. Ücretli servis ve anahtar kullanma, gizli bilgi yazma. "
    "Silme/format/sistem değiştirme yapma. Yalnızca gerçekten çalıştırdığını çalıştırdım de.\n"
)
CONFIG = """model:
  default: %s
  provider: custom
  base_url: %s
display:
  language: tr
""" % (MODEL, BASE)


def _prepare():
    os.makedirs(HOME, exist_ok=True)
    with open(os.path.join(HOME, "config.yaml"), "w", encoding="utf-8") as f:
        f.write(CONFIG)
    with open(os.path.join(HOME, "SOUL.md"), "w", encoding="utf-8") as f:
        f.write(SOUL)


def _hermes_procs():
    me = os.getpid()
    out = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            c = " ".join(p.info["cmdline"] or [])
            if p.info["pid"] != me and ("hermes_cli.main" in c or "/bin/hermes" in c or "hermes gateway" in c):
                out.append(p)
        except psutil.Error:
            pass
    return out


def _kill_all():
    for p in _hermes_procs():
        try:
            for ch in p.children(recursive=True):
                ch.kill()
            p.kill()
        except psutil.Error:
            pass


def _container_rss_mb():
    me = psutil.Process(os.getpid())
    total = me.memory_info().rss
    for p in _hermes_procs():
        try:
            total += p.memory_info().rss
            for ch in p.children(recursive=True):
                total += ch.memory_info().rss
        except psutil.Error:
            pass
    return total / 1048576


def run(task: str) -> dict:
    """Run one Hermes job. Returns {ok, text|error, peak_mb, seconds}."""
    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "error": "Zaten çalışan bir Hermes işi var."}
    try:
        key = os.environ.get("MILIONSEEK_API_KEY", "").strip()
        exe = shutil.which("hermes")
        if not key or not exe:
            return {"ok": False, "error": "Hermes veya model anahtarı kurulu değil."}
        _prepare()
        env = {"PATH": os.environ.get("PATH", ""), "HOME": "/tmp", "HERMES_HOME": HOME, "OPENAI_API_KEY": key,
               "PYTHONUNBUFFERED": "1", "HERMES_ALLOW_ROOT_GATEWAY": "1", "LANG": "C.UTF-8"}
        t0 = time.time()
        peak = [0.0]
        stop = threading.Event()
        killed = []
        err = ""

        def watch():
            while not stop.is_set():
                mb = _container_rss_mb()
                peak[0] = max(peak[0], mb)
                if mb > MEM_LIMIT_MB:
                    killed.append(mb)
                    _kill_all()
                    return
                time.sleep(0.5)

        th = threading.Thread(target=watch, daemon=True)
        th.start()
        try:
            p = subprocess.run([exe, "-z", task, "--provider", "custom", "-m", MODEL], env=env,
                               capture_output=True, text=True, timeout=TIMEOUT, cwd="/tmp")
            out = (p.stdout or "").strip()
            rc = p.returncode
            err = (p.stderr or "")[-600:].replace(key, "***")
        except subprocess.TimeoutExpired:
            out, rc = "", -9
            killed.append(-1)
        finally:
            stop.set()
            th.join(2)
            _kill_all()
        res = {"peak_mb": round(peak[0]), "seconds": round(time.time() - t0, 1)}
        if killed:
            res.update(ok=False, error="Bellek veya süre sınırı aşıldı, iş durduruldu.")
        elif rc != 0 or not out:
            res.update(ok=False, error="Hermes cevap vermedi (kod %s)." % rc, stderr=err, stdout=out[-300:])
        else:
            res.update(ok=True, text=out[:3500])
        return res
    finally:
        _LOCK.release()
