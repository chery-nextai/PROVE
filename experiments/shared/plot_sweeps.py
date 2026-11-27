"""Render Figure 6/7 from complete newly scored cells, with COVER axis definitions."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from experiments.shared.sensitivity_parameters import Parameters

INTERACTIONS=[('calls_tokens','max_llm_calls',[3,6,8],'max_tokens',[512,1024,2048]),
 ('probes_database','probe_cap',[1,2,4],'max_db_calls',[6,10,30]),
 ('requirements_tokens','requirement_cap',[3,5,8],'max_tokens',[512,2048]),
 ('samples_probes','sample_rows',[1,5,10],'probe_cap',[1,2,4])]


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cells',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(argv);data=json.loads(a.cells.read_text());cells=data['cells']
    if any(r['total']!=60 or r['scoreable']!=60 for r in cells):p.error('Figures require all original 60 questions per dataset, all scoreable')
    a.output.mkdir(parents=True,exist_ok=False)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    if data['kind']=='budget':
        values={(r['dataset'],r['parameters']['max_rounds'],r['parameters']['max_llm_calls'],r['parameters']['max_db_calls']):r for r in cells}
        if len(values)!=20:p.error('Expected 20 complete budget cells')
        fig,axes=plt.subplots(2,3,figsize=(7.15,4.0),sharey=True)
        for row,ds in enumerate(('spider','bird-sqlite')):
            for col in range(3):
                ax=axes[row,col];ax.set_ylim(0,100);ax.grid(axis='y',alpha=.3)
                ax.axhline(100*values[ds,3,6,30]['candidate_accuracy'],linestyle=':',color='gray')
            for llm in (6,8):axes[row,0].plot([1,2,3],[100*values[ds,x,llm,30]['final_accuracy'] for x in (1,2,3)],marker='o',label=f'LLM {llm}')
            axes[row,1].plot([4,6,8],[100*values[ds,3,x,30]['final_accuracy'] for x in (4,6,8)],marker='o')
            axes[row,2].plot([6,10,20,30],[100*values[ds,3,6,x]['final_accuracy'] for x in (6,10,20,30)],marker='o')
            axes[row,0].set_ylabel(ds+' EX (%)')
            for col,label in enumerate(['Proposal attempts','LLM calls','Database calls']):axes[row,col].set_xlabel(label)
        axes[0,0].legend();fig.tight_layout()
    else:
        from dataclasses import asdict
        lookup={(r['dataset'],tuple(sorted(r['parameters'].items()))):r for r in cells}
        fig,axes=plt.subplots(2,4,figsize=(13.5,6.8),layout='constrained')
        for row,ds in enumerate(('spider','bird-sqlite')):
            for col,(name,x,xs,y,ys) in enumerate(INTERACTIONS):
                selected=[]
                for yv in ys:
                    entries=[]
                    for xv in xs:
                        params=asdict(Parameters(max_llm_calls=8));params.update({x:xv,y:yv})
                        entries.append(lookup[ds,tuple(sorted(params.items()))])
                    selected.append(entries)
                ax=axes[row,col];im=ax.imshow([[100*r['final_accuracy'] for r in line] for line in selected],vmin=0,vmax=100,cmap='cividis',aspect='auto')
                ax.set_xticks(range(len(xs)),xs);ax.set_yticks(range(len(ys)),ys);ax.set_xlabel(x);ax.set_ylabel(ds+' / '+y);ax.set_title(name)
                for iy,line in enumerate(selected):
                    for ix,r in enumerate(line):ax.text(ix,iy,f"{100*r['final_accuracy']:.1f}%\nDB {r['mean_db']:.1f}",ha='center',va='center',color='white' if r['final_accuracy']<=.65 else 'black')
        fig.colorbar(im,ax=axes,label='EX (%)',shrink=.75)
    for suffix in ('pdf','svg','png'):fig.savefig(a.output/f'{data["kind"]}.{suffix}',dpi=200)
    plt.close(fig);print('Saved plots:',a.output)


if __name__=='__main__':main()
