"""Compare real raster source and rendered vector, never infer accuracy from SSIM."""
import argparse, io, json, math
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageCms
from skimage.metrics import structural_similarity
from skimage.color import rgb2lab, deltaE_ciede2000
from project import digest, CONFIG, guard
from vector_audit import audit

def load(p):
    with Image.open(p) as original:
        im=ImageOps.exif_transpose(original); alpha=im.convert('RGBA').getchannel('A')
        rgb=im.convert('RGB'); icc=im.info.get('icc_profile')
        if icc:
            rgb=ImageCms.profileToProfile(im.convert('CMYK') if im.mode=='CMYK' else rgb,ImageCms.ImageCmsProfile(io.BytesIO(icc)),ImageCms.createProfile('sRGB'),outputMode='RGB')
        elif im.mode=='CMYK': raise ValueError('untagged CMYK: establish color profile first')
        rgb.putalpha(alpha); return rgb

def compare(ref,candidate,mask=None,tolerance=5):
    if ref.size!=candidate.size: raise ValueError('dimensions differ; no resizing or alignment tricks')
    a=np.asarray(ref,dtype=np.int16); b=np.asarray(candidate,dtype=np.int16)
    if mask is None: mask=np.ones(a.shape[:2],dtype=bool)
    if not mask.any(): raise ValueError('empty evaluation region')
    # exact decoded RGBA, including hidden RGB; tolerance uses visible premultiplied RGBA.
    exact=np.max(np.abs(a-b),axis=2)
    af=a.astype(np.float32)/255; bf=b.astype(np.float32)/255
    ap=np.concatenate([af[:,:,:3]*af[:,:,3:],af[:,:,3:]],axis=2)
    bp=np.concatenate([bf[:,:,:3]*bf[:,:,3:],bf[:,:,3:]],axis=2)
    diff=np.max(np.abs(ap-bp)*255,axis=2)
    # Composite both against fixed black and white; use worst SSIM and DeltaE.
    comps=[]; ssims=[]; de=[]
    for bg in [0,1]:
        ac=ap[:,:,:3]+bg*(1-ap[:,:,3:]); bc=bp[:,:,:3]+bg*(1-bp[:,:,3:])
        if min(ac.shape[:2])>=7:
            _,sm=structural_similarity(ac,bc,data_range=1,channel_axis=2,full=True)
            ssims.append(float(sm.mean(axis=2)[mask].mean()))
        de.append(deltaE_ciede2000(rgb2lab(ac[mask].reshape(-1,1,3)),rgb2lab(bc[mask].reshape(-1,1,3))).reshape(-1))
        comps.append((ac,bc))
    de=np.maximum(*de); union=((a[:,:,3]>127)|(b[:,:,3]>127))&mask; inter=((a[:,:,3]>127)&(b[:,:,3]>127))&mask
    alpha_iou=float(inter.sum()/union.sum()) if union.any() else None
    if (a[:,:,3]==255).all() and (b[:,:,3]==255).all(): alpha_iou=None # opaque canvas is not a silhouette
    r={'pixels':int(mask.sum()),'exact_rgba_percent':float((exact[mask]==0).mean()*100),'tolerance_match_percent':float((diff[mask]<=tolerance+1e-4).mean()*100),'tolerance_8bit':tolerance,'ssim':min(ssims) if ssims else None,'mean_delta_e00':float(de.mean()),'p95_delta_e00':float(np.percentile(de,95)),'premultiplied_mae_8bit':float(np.abs(ap-bp)[mask].mean()*255),'alpha_iou':alpha_iou}
    return r,diff

def mask_iou(a,b):
    if a.shape!=b.shape: raise ValueError('mask dimensions differ')
    union=(a|b).sum(); return float((a&b).sum()/union) if union else None

def run(source,svg,out,regions=None,candidate_png=None,candidate_masks=None):
    ar=audit(svg)
    if ar['status']!='VERIFIED': raise ValueError(ar['errors'])
    ref=load(source); w,h=ref.size; vb=ar['viewBox']
    if not math.isclose(vb[2]/vb[3],w/h,rel_tol=1e-7): raise ValueError('viewBox ratio mismatch')
    if candidate_png:
        cand=load(candidate_png)
    else:
        import cairosvg
        cand=Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.read_bytes(),output_width=w,output_height=h))).convert('RGBA')
    metrics,diff=compare(ref,cand,tolerance=CONFIG['pixel_tolerance_8bit'])
    out.mkdir(exist_ok=False,parents=True)
    cand.save(out/'vector_render.png'); ref.save(out/'source_normalized.png')
    white=Image.new('RGBA',ref.size,'white'); a=Image.alpha_composite(white,ref).convert('RGB'); b=Image.alpha_composite(white,cand).convert('RGB')
    pair=Image.new('RGB',(w*2,h)); pair.paste(a,(0,0)); pair.paste(b,(w,0)); pair.save(out/'side_by_side.png')
    Image.blend(a,b,.5).save(out/'overlay.png')
    heat=np.zeros((h,w,3),dtype=np.uint8); heat[:,:,0]=np.clip(diff*4,0,255).astype('uint8'); heat[:,:,1]=np.clip(diff,0,255).astype('uint8'); Image.fromarray(heat).save(out/'difference.png')
    items=[]; mask_hashes={}; foreground=np.zeros((h,w),bool)
    if regions:
        for item in json.loads(regions.read_text()):
            x0,y0,x1,y1=item['bbox'];
            if not all(isinstance(v,int) for v in [x0,y0,x1,y1]) or not (0<=x0<x1<=w and 0<=y0<y1<=h): raise ValueError('invalid ROI')
            roi=np.zeros((h,w),bool); roi[y0:y1,x0:x1]=True; foreground|=roi
            rr,_=compare(ref.crop((x0,y0,x1,y1)),cand.crop((x0,y0,x1,y1)),tolerance=CONFIG['pixel_tolerance_8bit'])
            iou=None
            if 'source_mask' in item and candidate_masks:
                import re
                if not re.fullmatch(r'[A-Za-z0-9_-]+',item['id']): raise ValueError('unsafe component ID')
                mask_name=Path(item['source_mask'])
                if mask_name.is_absolute() or mask_name.drive:
                    raise ValueError('source mask must be relative to regions file')
                regions_dir=regions.absolute().parent
                candidate_dir=candidate_masks.absolute()
                sp=guard(regions_dir,regions_dir/mask_name)
                cp=guard(candidate_dir,candidate_dir/(item['id']+'.png'))
                mask_hashes[item['id']]=digest(sp)
                m1=np.asarray(Image.open(sp).convert('L'))>127; m2=np.asarray(Image.open(cp).convert('L'))>127
                if m1.shape!=(h,w) or m2.shape!=(h,w): raise ValueError('mask dimensions differ from reference')
                iou=mask_iou(m1&roi,m2&roi)
            items.append({'id':item['id'],'bbox':item['bbox'],'metrics':rr,'shape_iou':iou,'component_presence':'NEEDS_VISUAL_REVIEW'})
    fg,_=compare(ref,cand,foreground,CONFIG['pixel_tolerance_8bit']) if foreground.any() else (None,None)
    r={'source_sha256':digest(source),'svg_sha256':digest(svg),'candidate_png_sha256':digest(candidate_png) if candidate_png else None,'render_sha256':digest(out/'vector_render.png'),'dimensions':[w,h],'canvas':metrics,'foreground_roi':fg,'components':items,'regions_sha256':digest(regions) if regions else None,'source_mask_hashes':mask_hashes,'audit':ar,'note':'Metrics are not a universal accuracy score; component coverage and editability require inspection. ROI union may include background. Masks must be independently derived and visually checked.'}
    (out/'metrics.json').write_text(json.dumps(r,indent=2,allow_nan=False)); return r
if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('source',type=Path); a.add_argument('svg',type=Path); a.add_argument('out',type=Path); a.add_argument('--regions',type=Path); a.add_argument('--candidate-png',type=Path); a.add_argument('--candidate-masks',type=Path); x=a.parse_args(); print(json.dumps(run(x.source,x.svg,x.out,x.regions,x.candidate_png,x.candidate_masks),indent=2))
