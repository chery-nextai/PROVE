"""Paired per-question component gains/losses, as used in COVER ablation analysis."""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prove.data import read_rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--full',type=Path,required=True)
    p.add_argument('--variant',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    def indexed(path):
        rows=read_rows(path);out={r['qid']:r for r in rows}
        if len(out)!=len(rows):raise ValueError('Duplicate qid')
        return out
    full,variant=indexed(a.full),indexed(a.variant)
    if set(full)!=set(variant):raise ValueError('Unpaired question sets')
    if any(full[q]['candidate_correct']!=variant[q]['candidate_correct'] for q in full):raise ValueError('Input baseline labels differ')
    if a.output.exists():p.error('Choose a new output')
    result=dict(gained=[],lost=[],unscoreable=[])
    for q in sorted(full):
        f,v=full[q],variant[q]
        if f['status']!='ok' or v['status']!='ok':result['unscoreable'].append(q)
        elif f['final_correct'] and not v['final_correct']:result['lost'].append(q)
        elif not f['final_correct'] and v['final_correct']:result['gained'].append(q)
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print({k:len(v) for k,v in result.items()})


if __name__=='__main__':main()
