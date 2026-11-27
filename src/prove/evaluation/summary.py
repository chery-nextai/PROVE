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
    lines = ['# SQL execution evaluation', '',f"Evaluator: `{summary['metric']}`; gold: `{summary['gold']}`.",
             f"Scope: {summary['scope']}; new model calls: 0.", '',
             '| Difficulty | Total | Scoreable | Candidate correct / EX | Final correct / EX | Gain (pp) | Fixes | Regressions |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for level,row in [('All',summary['overall']),*summary['by_difficulty'].items()]:
        delta='N/A' if row['improvement_pp'] is None else f"{row['improvement_pp']:+.2f}"
        lines.append(f"| {level} | {row['total']} | {row['scoreable']} | {row['candidate_correct']} / "
                     f"{pct(row['candidate_accuracy'])} | {row['final_correct']} / {pct(row['final_accuracy'])} | "
                     f"{delta} | {row['fixes']} | {row['regressions']} |")
    lines += ['',f"Unscoreable: {summary['overall']['unscoreable']}. Prediction execution failures count as wrong; gold and infrastructure failures are reported separately.",
              'EX uses scoreable cases; summary.json also reports all-case lower bounds. Unscoreable cases prevent a complete valid evaluation.',
              'Single-database Spider results are not the full test-suite metric. See manifest.json for database coverage, settings and hashes.',
              'Third-party gold labels do not imply complete human adjudication.']
    if 'source_failed_cases' in summary:
        lines += [f"Source repair model/infrastructure failures: {summary['source_failed_cases']} cases; saved final SQL is scored, retaining failures and abstentions."]
    if 'comparison' in summary:
        lines += ['',f"Compared with the selected report, {summary['comparison']['changed_cases']} cases changed score or status; see score_changes.jsonl."]
    return '\n'.join(lines)+'\n'
