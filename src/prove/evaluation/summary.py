"""Shared before/after counts; report full_analysis denominators and unscoreable cases."""
from collections import Counter


def summarize(rows, *, metric, gold, levels):
    def group(selected):
        valid = [r for r in selected if r['status']=='ok']
        n,total = len(valid),len(selected)
        before = sum(r['candidate_correct'] for r in valid)
        after = sum(r['final_correct'] for r in valid)
        fixes = sum(not r['candidate_correct'] and r['final_correct'] for r in valid)
        regressions = sum(r['candidate_correct'] and not r['final_correct'] for r in valid)
        return dict(total=total,scoreable=n,unscoreable=total-n,
                    candidate_correct=before,final_correct=after,
                    candidate_accuracy=before/n if n else None,final_accuracy=after/n if n else None,
                    improvement_pp=100*(after-before)/n if n else None,
                    candidate_accuracy_all_lower_bound=before/total if total else None,
                    final_accuracy_all_lower_bound=after/total if total else None,
                    fixes=fixes,regressions=regressions,net_fixes=fixes-regressions,
                    both_correct=sum(r['candidate_correct'] and r['final_correct'] for r in valid),
                    both_wrong=sum(not r['candidate_correct'] and not r['final_correct'] for r in valid))
    return dict(metric=metric,gold=gold,overall=group(rows),
                statuses=dict(Counter(r['status'] for r in rows)),
                by_difficulty={level:group([r for r in rows if r['difficulty']==level]) for level in levels})


def report(summary):
    def pct(value):
        return 'N/A' if value is None else f'{100*value:.2f}%'
    lines = ['# SQL 执行评估', '',f"评估器：`{summary['metric']}`；gold：`{summary['gold']}`。",
             f"范围：{summary['scope']}；新增模型调用：0。", '',
             '| 难度 | 总数 | 可判定 | PROVE前正确数 / EX | PROVE后正确数 / EX | 提升百分点 | 改对 | 改坏 |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for level,row in [('全集',summary['overall']),*summary['by_difficulty'].items()]:
        delta='N/A' if row['improvement_pp'] is None else f"{row['improvement_pp']:+.2f}"
        lines.append(f"| {level} | {row['total']} | {row['scoreable']} | {row['candidate_correct']} / "
                     f"{pct(row['candidate_accuracy'])} | {row['final_correct']} / {pct(row['final_accuracy'])} | "
                     f"{delta} | {row['fixes']} | {row['regressions']} |")
    lines += ['',f"未判定：{summary['overall']['unscoreable']}。预测执行失败计错；gold/基础设施失败独立标记。",
              'EX表使用可判定分母；summary.json另保留全量分母下界。存在未判定时，本次评估不视为完整有效结果。',
              'Spider单库结果不称为完整test-suite；测试库覆盖、参数、源码与输入哈希见manifest.json。',
              '使用指定第三方gold时，其标签不表示全部修正已人工确认。']
    if 'source_failed_cases' in summary:
        lines += [f"原修复运行模型/基础设施错误：{summary['source_failed_cases']}题；按已保存最终SQL评分，失败与弃权均保留。"]
    if 'comparison' in summary:
        lines += ['',f"相对指定历史报告，共{summary['comparison']['changed_cases']}题的得分或状态变化，见score_changes.jsonl。"]
    return '\n'.join(lines)+'\n'
