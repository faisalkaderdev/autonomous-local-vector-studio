"""Evidence-based version selection; actual geometry edits are performed by the agent."""
import argparse,json,math
from pathlib import Path
from project import CONFIG

def score(r):
    if r['audit']['status']!='VERIFIED' or not r['components'] or not r['foreground_roi']: raise ValueError('missing component comparison')
    ms=[r['canvas'],r['foreground_roi']]+[x['metrics'] for x in r['components']]
    # Weakest component first, then worst error; do not hide failures in background.
    return (min(x['tolerance_match_percent'] for x in ms),-max(x['mean_delta_e00'] for x in ms),min((x['ssim'] if x['ssim'] is not None else -1) for x in ms))

def targets(r):
    ms=[r['canvas'],r['foreground_roi']]+[x['metrics'] for x in r['components']]
    return all(m is not None and m['tolerance_match_percent']>=CONFIG['target_tolerance_match'] and m['ssim'] is not None and m['ssim']>=CONFIG['target_ssim'] and m['mean_delta_e00']<=CONFIG['target_mean_delta_e00'] for m in ms) and all(x['shape_iou'] is not None and x['shape_iou']>=CONFIG['target_iou'] for x in r['components'])

def select(rows):
    if not rows or len(rows)>CONFIG['max_iterations']+1: raise ValueError('invalid version count')
    first=rows[0]; keys=('source_sha256','regions_sha256','source_mask_hashes','dimensions')
    if not first['regions_sha256'] or any(any(r[k]!=first[k] for k in keys) for r in rows): raise ValueError('inconsistent evaluation basis')
    seen=set(); best=0; stagnant=0
    for i,r in enumerate(rows):
        if r['svg_sha256'] in seen: raise ValueError('duplicate iteration')
        seen.add(r['svg_sha256']); sc=score(r)
        if i and sc>score(rows[best]): best=i; stagnant=0
        elif i: stagnant+=1
    stop='METRIC_TARGETS_MET_VISUAL_REVIEW_REQUIRED' if targets(rows[best]) else 'MAX_ITERATIONS' if len(rows)>=CONFIG['max_iterations']+1 else 'CHANGE_STRATEGY_OR_STOP' if stagnant>=CONFIG['max_stagnant_iterations'] else 'CORRECT_WEAKEST_COMPONENTS'
    return {'best_index':best,'best_svg_sha256':rows[best]['svg_sha256'],'stagnant_iterations':stagnant,'next':stop,'scores':[score(r) for r in rows]}
if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('metrics',nargs='+',type=Path); x=a.parse_args(); print(json.dumps(select([json.loads(p.read_text()) for p in x.metrics]),indent=2))
