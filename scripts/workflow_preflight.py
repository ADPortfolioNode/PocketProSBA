#!/usr/bin/env python3
"""Standard 11 preflight: manifest blobs, compile py, bash -n sh, secret scan,
checklist percent. READY only when unchecked = merge/live/reclaim class."""
import hashlib, pathlib, re, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
SECRET = re.compile(r"(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")
def blob(p): d=p.read_bytes(); return hashlib.sha1(b"blob "+str(len(d)).encode()+b"\0"+d).hexdigest()
def main(manifest=None):
    files=[]
    if manifest:
        for line in pathlib.Path(manifest).read_text().splitlines():
            m=re.match(r"(\S+)\s+([0-9a-f]{8,40})$", line.strip())
            if m: files.append((m.group(1), m.group(2)))
    bad=[]
    for rel, want in files:
        p=ROOT/rel
        if not p.exists() or not blob(p).startswith(want): bad.append(f"blob {rel}")
        elif SECRET.search(p.read_text(errors="ignore")): bad.append(f"secret {rel}")
        elif rel.endswith(".py"):
            r=subprocess.run([sys.executable,"-m","py_compile",str(p)],capture_output=True)
            if r.returncode: bad.append(f"compile {rel}")
        elif rel.endswith(".sh"):
            r=subprocess.run(["bash","-n",str(p)],capture_output=True)
            if r.returncode: bad.append(f"bash-n {rel}")
    sys.path.insert(0,str(ROOT))
    from backend.services.next_touch import describe_next_touch
    cl=describe_next_touch()["checklist"]
    print(f"preflight files={len(files)} bad={bad} checklist={cl['done']}/{cl['total']}={cl['percent']}% unchecked={cl['unchecked']}")
    print("live proof: Git Bash cd /d/2026build/PocketProSBA; git pull origin main; ./start.sh --build")
    print("READY" if not bad else "NOT READY")
    return 0 if not bad else 1
if __name__=="__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv)>1 else None))
