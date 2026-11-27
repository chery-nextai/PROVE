"""§V-F / Table VI及残留错误：从已有完整轨迹导出案例证据。
在PROVE根目录执行（只读输入、写新导出文件，不调用模型或数据库）：
    .venv/bin/python experiments/case_studies/export_repair_cases.py --runs /path/to/runs.json --output /path/to/new-case-export
runs.json格式：{"spider":"/absolute/path/cases.jsonl", "cspider":"/absolute/path/cases.jsonl", ...}。
必须提供SELECTED中八个数据集及全部指定题号；轨迹须含非空trace和model_log。
--output须不存在。成功标志：Exported 11 cases，导出按数据集/题号组织，含来源SHA-256。
边界：导出不调用修复、不评分，不自动证明论文叙述成立，紧凑预测不能还原中间事件。
题号含Table VI正例与正文残留错误，不能把全部导出项都叫成功修复。
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from prove.data import read_rows,sha256

SELECTED={'spider':[820,499,566],'cspider':[54],'spider-syn':[7],'spider-realistic':[74],
          'spider-dk':[30],'bird-sqlite':[49,186],'bird-mysql':[72],'bird-postgresql':[12]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runs',type=Path,required=True,help='JSON mapping dataset to actual cases.jsonl')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();mapping=json.loads(a.runs.read_text());records=[]
    for ds,qids in SELECTED.items():
        if ds not in mapping:raise ValueError('Missing dataset: '+ds)
        path=Path(mapping[ds]);index={r['qid']:r for r in read_rows(path)}
        for qid in qids:
            row=index[qid]
            if not row.get('trace') or not row.get('model_log'):raise ValueError(f'{ds}/{qid}: full trajectory unavailable; compact predictions cannot prove probe narrative')
            records.append(dict(dataset=ds,source=str(path.resolve()),source_sha256=sha256(path),case=row))
    a.output.mkdir(parents=True,exist_ok=False)
    for item in records:
        ds=item['dataset'];qid=item['case']['qid'];dest=a.output/ds/f'{qid}.json';dest.parent.mkdir(exist_ok=True);dest.write_text(json.dumps(item,ensure_ascii=False,indent=2)+'\n')
    print('Exported',len(records),'cases; SQL/gold rescoring and narrative review are still required')


if __name__=='__main__':main()
