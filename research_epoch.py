"""Active prospective evaluation epoch. Old records belong only to private backup."""
from datetime import datetime, timezone, timedelta
import os, json, tempfile
from pathlib import Path
EPOCH="V150-2026-12-24"
EPOCH_AT="2026-12-24T14:56:00+08:00"
CST=timezone(timedelta(hours=8))
START=datetime.fromisoformat(EPOCH_AT)
META={"research_epoch":EPOCH,"epoch_started_at":EPOCH_AT}
def epoch_docs_ok(*docs):
    return all(isinstance(d,dict) and d.get("research_epoch")==EPOCH and d.get("epoch_started_at")==EPOCH_AT for d in docs)
def require_epoch(*docs):
    if not epoch_docs_ok(*docs):raise SystemExit("V150 active epoch not initialized; refusing to create or settle new official records.")
def atomic_json(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix="."+path.name+".",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
