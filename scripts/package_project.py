"""Package explicitly selected verified project artifacts, no silent source inclusion."""
import argparse,json,zipfile,os
from pathlib import Path
from project import guard,digest,CONFIG,verify

def pack(project,manifest,selection,out):
    guard(project,out); guard(project,manifest)
    if verify(project,manifest)['status']!='VERIFIED': raise ValueError('manifest verification failed')
    rows={r['path']:r for r in json.loads(manifest.read_text())['files']}
    if not selection or len(set(selection))!=len(selection): raise ValueError('empty or duplicate selection')
    if not any(Path(p).suffix.lower()=='.svg' for p in selection): raise ValueError('no SVG')
    for name in selection:
        if name not in rows: raise ValueError('not recorded: '+name)
        p=guard(project,project/name)
        if not p.is_file() or digest(p)!=rows[name]['sha256']: raise ValueError('changed file: '+name)
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
        for name in selection:z.write(project/name,Path(name).as_posix())
        z.writestr('File_Manifest.json',json.dumps({'files':[dict(rows[name],path=Path(name).as_posix()) for name in selection]},indent=2))
    with zipfile.ZipFile(out) as z:
        if z.testzip(): raise IOError('archive CRC failure')
        if len(z.namelist())!=len(selection)+1: raise IOError('archive inventory mismatch')
    return {'path':str(out),'sha256':digest(out),'bytes':out.stat().st_size,'status':'ZIP_CRC_VERIFIED'}
if __name__=='__main__':
    if os.name!='nt': raise SystemExit('Windows required')
    a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('project',type=Path);a.add_argument('manifest',type=Path);a.add_argument('selection',type=Path);a.add_argument('out',type=Path);x=a.parse_args();p=guard(x.root,x.project);print(json.dumps(pack(p,x.manifest,json.loads(x.selection.read_text()),x.out)))
