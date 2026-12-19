"""Windows-only project management. The CLI requires an explicitly selected root."""
import argparse, hashlib, json, os, re, uuid
from pathlib import Path
from datetime import datetime, timezone
CONFIG=json.loads((Path(__file__).resolve().parents[1]/'config/output.json').read_text())

def digest(p):
    with open(p,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def guard(root, dest):
    root=Path(root); dest=Path(dest)
    if not root.is_absolute() or not dest.is_absolute(): raise ValueError('absolute paths required')
    if '..' in dest.parts: raise ValueError('traversal prohibited')
    if not dest.resolve().is_relative_to(root.resolve()): raise ValueError('outside root')
    # Deny symlinks/reparse points, even if they currently resolve inside the root.
    for p in [dest,*dest.parents]:
        if p.is_symlink() or (p.exists() and getattr(p.lstat(),'st_file_attributes',0)&1024):
            raise ValueError('link/reparse point: '+str(p))
    return dest

def write_new(p,data):
    with open(p,'x',encoding='utf-8') as f: json.dump(data,f,indent=2,ensure_ascii=False)

def inspect(root):
    guard(root,root)
    if not root.is_dir(): raise FileNotFoundError(root)
    entries=[]
    for p in sorted(root.iterdir(),key=lambda p:p.name.casefold()):
        if not p.is_dir(): continue
        try: guard(root,p)
        except ValueError: continue
        entries.append({'name':p.name,'folders':sorted(x.name for x in p.iterdir() if x.is_dir() and not x.is_symlink())})
    return entries

def preflight(root):
    entries=inspect(root)
    probe=guard(root,root/('.vector-probe-'+uuid.uuid4().hex))
    token=uuid.uuid4().hex
    with probe.open('x',encoding='ascii') as f: f.write(token)
    try:
        if probe.read_text()!=token: raise IOError('write probe mismatch')
    finally: probe.unlink()
    return {'root':str(root),'status':'WRITABLE','existing_projects':entries}

def allocate(root,subject,source,roles,stock=False):
    evidence=preflight(root)
    required=CONFIG['roles']+(['Adobe_Stock'] if stock else [])
    if set(roles)!=set(required): raise ValueError('missing or extra role')
    for value in roles.values():
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,79}',value) or value.endswith(' '): raise ValueError('unsafe folder name')
        if value.upper().split('.')[0] in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}: raise ValueError('reserved folder name')
    if len(set(x.casefold() for x in roles.values()))!=len(roles): raise ValueError('duplicate folder mapping')
    sha=digest(source)
    slug=re.sub(r'[^A-Za-z0-9_-]+','-',subject).strip('-_')[:60] or 'vector'
    p=guard(root,root/(slug+'__'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')+'__'+uuid.uuid4().hex[:8]))
    p.mkdir(exist_ok=False)
    for v in roles.values(): guard(p,p/v).mkdir()
    dest=guard(p,p/roles['Input']/('Original_Reference'+Path(source).suffix.lower()))
    with open(source,'rb') as src,dest.open('xb') as dst:
        import shutil; shutil.copyfileobj(src,dst)
    if digest(dest)!=sha: raise IOError('source copy hash mismatch')
    manifest={'schema':1,'project':str(p),'roles':roles,'reference':str(dest),'reference_sha256':sha,'preflight':evidence}
    write_new(p/'project.json',manifest)
    return manifest

def find_existing(root,sha):
    hits=[]
    for entry in inspect(root):
        p=guard(root,root/entry['name']/'project.json')
        if not p.is_file(): continue
        try:
            m=json.loads(p.read_text()); ref=guard(p.parent,Path(m['reference']))
            if m['reference_sha256']==sha and ref.is_file() and digest(ref)==sha: hits.append(str(p.parent))
        except (ValueError,KeyError,OSError): continue
    return hits

def manifest(root,project,out):
    p=guard(root,project); out=guard(p,out)
    if p.parent.resolve()!=root.resolve(): raise ValueError('must be a direct project')
    files=[]
    for folder,dirs,names in os.walk(p,followlinks=False):
        for d in dirs: guard(p,Path(folder)/d)
        for n in names:
            x=guard(p,Path(folder)/n)
            if x==out: continue
            files.append({'path':str(x.relative_to(p)),'sha256':digest(x),'bytes':x.stat().st_size})
    write_new(out,{'project':str(p),'files':sorted(files,key=lambda x:x['path'])})
    return verify(p,out)

def verify(p,m):
    rows=json.loads(m.read_text())['files']; errors=[]
    for r in rows:
        x=guard(p,p/r['path'])
        if not x.is_file() or x.stat().st_size!=r['bytes'] or digest(x)!=r['sha256']: errors.append(r['path'])
    return {'status':'VERIFIED' if rows and not errors else 'FAILED','count':len(rows),'errors':errors}

def main():
    if os.name!='nt': raise SystemExit('BLOCKED: run on authorized Windows PC, no fallback')
    a=argparse.ArgumentParser(); a.add_argument('--root',type=Path,required=True); s=a.add_subparsers(dest='cmd',required=True)
    s.add_parser('preflight'); f=s.add_parser('find'); f.add_argument('source',type=Path)
    n=s.add_parser('new'); n.add_argument('source',type=Path); n.add_argument('subject'); n.add_argument('--mapping',type=Path,required=True); n.add_argument('--stock',action='store_true')
    g=s.add_parser('guard'); g.add_argument('project',type=Path); g.add_argument('path',type=Path)
    for cmd in ['manifest','verify']:
        z=s.add_parser(cmd); z.add_argument('project',type=Path); z.add_argument('file',type=Path)
    x=a.parse_args(); root=guard(x.root,x.root)
    if x.cmd=='preflight': r=preflight(root)
    elif x.cmd=='find': r=find_existing(root,digest(x.source))
    elif x.cmd=='new': r=allocate(root,x.subject,x.source,json.loads(x.mapping.read_text()),x.stock)
    else:
        p=guard(root,x.project)
        if p.parent.resolve()!=root.resolve() or not (p/'project.json').is_file(): raise ValueError('invalid project')
        if x.cmd=='guard': r={'path':str(guard(p,x.path))}
        elif x.cmd=='manifest': r=manifest(root,p,x.file)
        else: r=verify(p,guard(p,x.file))
    print(json.dumps(r,indent=2)); return 2 if isinstance(r,dict) and r.get('status')=='FAILED' else 0
if __name__=='__main__': raise SystemExit(main())
