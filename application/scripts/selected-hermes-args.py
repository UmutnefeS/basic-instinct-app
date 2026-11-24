import sqlite3,re
try:
    r=sqlite3.connect("jobs/model-selection.sqlite3").execute("select provider,model from choice where id=1").fetchone()
    if r and r[0] in ("nous","milionseek") and re.fullmatch(r"[A-Za-z0-9._:/-]{1,120}",r[1]):
        print("--provider",r[0],"--model",r[1])
except Exception:
    pass
