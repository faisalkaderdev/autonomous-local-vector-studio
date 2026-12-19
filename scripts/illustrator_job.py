"""Generate JSX and PowerShell on the actual Windows project. No claim of execution."""
import argparse,json,os
from pathlib import Path
from project import guard,CONFIG,write_new,digest
from vector_audit import audit
JSX=r'''#target illustrator
(function(){
var source=new File(__SOURCE__), ai=new File(__AI__), png=new File(__PNG__), log=new File(__LOG__);
var doc=null, reopened=null, lines=[], old=app.userInteractionLevel;
function put(k,v){lines.push(k+'='+String(v).replace(/[\r\n]/g,' '));}
function counts(d,p){put(p+'PATHS',d.pathItems.length);put(p+'GROUPS',d.groupItems.length);put(p+'LAYERS',d.layers.length);put(p+'TEXT',d.textFrames.length);put(p+'RASTER',d.rasterItems.length);put(p+'PLACED',d.placedItems.length);if(d.pathItems.length<1||d.rasterItems.length||d.placedItems.length)throw Error('not pure vector');}
try{
app.userInteractionLevel=UserInteractionLevel.DONTDISPLAYALERTS;
if(!source.exists||ai.exists||png.exists||log.exists)throw Error('missing source or output collision');
put('VERSION',app.version);doc=app.open(source);counts(doc,'IMPORT_');
var opt=new IllustratorSaveOptions();opt.pdfCompatible=true;doc.saveAs(ai,opt);if(!ai.exists)throw Error('save failed');doc.close(SaveOptions.DONOTSAVECHANGES);doc=null;
reopened=app.open(ai);put('AI_REOPENED','YES');counts(reopened,'REOPEN_');
if(reopened.artboards.length!=1)throw Error('expected one artboard');var r=reopened.artboards[0].artboardRect;put('WIDTH',r[2]-r[0]);put('HEIGHT',r[1]-r[3]);put('COLOR',reopened.documentColorSpace);
for(var i=0;i<reopened.textFrames.length;i++){put('TEXT_'+i,reopened.textFrames[i].contents);put('FONT_'+i,reopened.textFrames[i].textRange.characterAttributes.textFont.name);}
var opts=new ExportOptionsPNG24();opts.antiAliasing=true;opts.transparency=true;opts.artBoardClipping=true;opts.horizontalScale=__SCALEX__;opts.verticalScale=__SCALEY__;reopened.exportFile(png,ExportType.PNG24,opts);if(!png.exists)throw Error('preview missing');
reopened.close(SaveOptions.DONOTSAVECHANGES);reopened=null;put('RESULT','OK');
}catch(e){put('RESULT','ERROR');put('ERROR',e.message);}finally{try{if(doc)doc.close(SaveOptions.DONOTSAVECHANGES);}catch(e){}try{if(reopened)reopened.close(SaveOptions.DONOTSAVECHANGES);}catch(e){}app.userInteractionLevel=old;if(!log.exists&&log.open('w')){for(var j=0;j<lines.length;j++)log.writeln(lines[j]);log.close();}}
})();'''
def generate(project,source,ai,png,log,jsx,ps1,width,height,art_w,art_h):
    paths=[guard(project,p) for p in [source,ai,png,log,jsx,ps1]]
    if len(set(paths))!=len(paths) or any(p.exists() for p in paths[1:]): raise FileExistsError('output collision')
    if audit(source)['status']!='VERIFIED': raise ValueError('audit failed')
    if min(width,height,art_w,art_h)<=0: raise ValueError('invalid dimensions')
    if png.suffix.lower()!='.png' or ai.suffix.lower()!='.ai': raise ValueError('bad extension')
    s=JSX
    for k,v in zip(['SOURCE','AI','PNG','LOG'],paths[:4]): s=s.replace('__'+k+'__',json.dumps(str(v).replace('\\','/')))
    s=s.replace('__SCALEX__',str(100*width/art_w)).replace('__SCALEY__',str(100*height/art_h))
    with jsx.open('x',encoding='utf-8') as f:f.write(s)
    q=lambda p:"'"+str(p).replace("'","''")+"'"
    with ps1.open('x',encoding='utf-8') as f:f.write("$ErrorActionPreference='Stop'\n$ai=New-Object -ComObject Illustrator.Application\n$null=$ai.DoJavaScriptFile("+q(jsx)+")\n$log=Get-Content -LiteralPath "+q(log)+" -Raw\nWrite-Output $log\nif($log -notmatch '(?m)^RESULT=OK\\s*$'){throw 'Illustrator failed'}\nGet-FileHash -Algorithm SHA256 -LiteralPath "+','.join(q(p) for p in [source,ai,png,log])+"\n")
    return {'status':'GENERATED_NOT_EXECUTED','source_sha256':digest(source)}

def check_log(log,ai,png,source,expected_w,expected_h):
    pairs=[line.split('=',1) for line in log.read_text(encoding='utf-8-sig').splitlines() if '=' in line]; d=dict(pairs)
    if len(pairs)!=len(d): raise ValueError('duplicate log keys')
    needed={'RESULT':'OK','AI_REOPENED':'YES','REOPEN_RASTER':'0','REOPEN_PLACED':'0','IMPORT_RASTER':'0','IMPORT_PLACED':'0'}
    if any(d.get(k)!=v for k,v in needed.items()) or int(d.get('REOPEN_PATHS',0))<1 or int(d.get('IMPORT_PATHS',0))<1: raise ValueError('reopen gates failed')
    if abs(float(d['WIDTH'])/float(d['HEIGHT'])-expected_w/expected_h)>1e-6: raise ValueError('reopened artboard ratio mismatch')
    from PIL import Image
    with Image.open(png) as p:
        if p.size!=(expected_w,expected_h): raise ValueError('reopened PNG size mismatch')
    if not ai.is_file() or ai.stat().st_size==0: raise ValueError('missing AI')
    return {'status':'STRUCTURAL_EVIDENCE_CHECKED','sha256':{k:digest(v) for k,v in {'ai':ai,'png':png,'source':source,'log':log}.items()},'log':d,'note':'Actual execution provenance, text, and reopened PNG comparison still required.'}
if __name__=='__main__':
    if os.name!='nt': raise SystemExit('Windows required')
    a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('project',type=Path);a.add_argument('source',type=Path);a.add_argument('ai',type=Path);a.add_argument('png',type=Path);a.add_argument('log',type=Path);a.add_argument('jsx',type=Path);a.add_argument('ps1',type=Path);a.add_argument('width',type=int);a.add_argument('height',type=int);a.add_argument('art_w',type=float);a.add_argument('art_h',type=float);x=a.parse_args();p=guard(x.root,x.project); print(json.dumps(generate(p,x.source,x.ai,x.png,x.log,x.jsx,x.ps1,x.width,x.height,x.art_w,x.art_h)))
