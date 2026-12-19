"""Restrictive standalone SVG audit: native vector only, no resource fetches."""
import argparse,json,re,math,xml.etree.ElementTree as ET
from pathlib import Path
from project import digest
GEOMETRY={'path','rect','circle','ellipse','polygon','polyline','line'}
ALLOWED=GEOMETRY|{'svg','g','defs','title','desc','linearGradient','radialGradient','stop','clipPath','mask','use','symbol','text','tspan'}
def audit(p):
    raw=Path(p).read_text(encoding='utf-8-sig'); errors=[]; ids=set(); refs=[]; counts={}; vb=[]
    if re.search(r'<!DOCTYPE|<!ENTITY|<\?xml-stylesheet|@import|javascript:|data:',raw,re.I): return {'status':'FAILED','errors':['unsafe markup']}
    try: root=ET.fromstring(raw)
    except ET.ParseError as e: return {'status':'FAILED','errors':[str(e)]}
    if root.tag!='{http://www.w3.org/2000/svg}svg': errors.append('not namespaced SVG')
    try:
        vb=[float(x) for x in re.split(r'[,\s]+',root.attrib['viewBox'].strip())]; 
        if len(vb)!=4 or not all(map(math.isfinite,vb)) or min(vb[2:])<=0: raise ValueError('invalid viewBox')
    except (KeyError,ValueError,AssertionError): errors.append('invalid viewBox')
    for e in root.iter():
        tag=e.tag.split('}')[-1]; counts[tag]=counts.get(tag,0)+1
        if tag not in ALLOWED or not e.tag.startswith('{http://www.w3.org/2000/svg}'): errors.append('forbidden tag '+tag)
        for k,v in e.attrib.items():
            k=k.split('}')[-1]; v=v.strip()
            if k.lower().startswith('on') or k in {'base','src','style'}: errors.append('forbidden attribute '+k)
            if k=='id':
                if v in ids: errors.append('duplicate ID '+v)
                ids.add(v)
            if k=='href':
                if not v.startswith('#'): errors.append('external href')
                else: refs.append(v[1:])
            if '\\' in v: errors.append('escaped attribute unsupported')
            for match in re.finditer(r'url\s*\((.*?)\)',v,re.I):
                link=match.group(1).strip().strip('\"\'')
                if not link.startswith('#'): errors.append('external URL')
                else: refs.append(link[1:])
    if set(refs)-ids: errors.append('unresolved local reference')
    if not sum(counts.get(k,0) for k in GEOMETRY): errors.append('no vector primitives')
    return {'status':'FAILED' if errors else 'VERIFIED','sha256':digest(p),'errors':errors,'counts':counts,'viewBox':vb,'live_text':counts.get('text',0)}
if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('svg',type=Path); a.add_argument('--out',type=Path,required=True); x=a.parse_args(); r=audit(x.svg)
    with x.out.open('x') as f: json.dump(r,f,indent=2)
    print(json.dumps(r)); raise SystemExit(0 if r['status']=='VERIFIED' else 2)
