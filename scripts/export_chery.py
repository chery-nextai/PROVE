"""Rebuild decision-based Chery-SQL from a supplied review workbook, without model labels."""
import argparse
from collections import Counter
import json
from pathlib import Path

from prove.data import read_rows, sha256
from prove.runtime.storage import write_json, write_jsonl


COLUMNS = {'auto-official': 'official_sql', 'official': 'official_sql', 'official/final': 'official_sql',
           'final': 'final_sql', 'curated': 'curated_sql', 'candidate': 'candidate_sql', 'custom': 'human_sql'}


def export(review, official, output, dialect='sqlite', audit_source=False):
    import openpyxl
    from prove.database import query
    records = read_rows(official)
    workbook = openpyxl.load_workbook(review, read_only=True, data_only=True)
    try:
        iterator = workbook['gold_review'].iter_rows(values_only=True)
        header = next(iterator)
        result = []
        for values in iterator:
            if all(value is None or value == '' for value in values):
                continue
            i = len(result)
            row = dict(zip(header, values))
            if i >= len(records) or row.get('qid') != records[i]['qid'] or row.get('db_id') != records[i]['db_id']:
                raise ValueError('Review/official alignment mismatch')
            if row.get('question') != records[i]['question']:
                raise ValueError(f'Review/official question mismatch at {i}')
            canonical = lambda sql: query(sql, dialect).sql(dialect=dialect)
            source_matches = row.get('official_sql') == records[i]['gold_sql']
            if not source_matches:
                try:
                    source_matches = canonical(row.get('official_sql', '')) == canonical(records[i]['gold_sql'])
                except Exception:
                    source_matches = False
            if not source_matches and not audit_source:
                raise ValueError(f'Review/official SQL mismatch at {i}')
            decision = str(row.get('decision') or '').strip()
            if decision and decision not in COLUMNS:
                raise ValueError(f'Unknown decision at {i}')
            column = COLUMNS.get(decision)
            sql = row.get(column) if column else None
            state = 'selected_by_review_decision' if column else 'unreviewed_official_fallback'
            if not isinstance(sql, str) or not sql.strip():
                if decision and decision != 'custom':
                    raise ValueError(f'Missing selected SQL at {i}')
                sql = row.get('official_sql')
                state = 'custom_missing_official_fallback' if decision else state
            if not isinstance(sql, str) or not sql.strip():
                raise ValueError(f'Missing official fallback at {i}')
            parse_error = None
            try:
                query(sql, dialect)
            except Exception as error:
                if not audit_source:
                    raise
                parse_error = str(error)
            result.append(dict(qid=records[i]['qid'], db_id=records[i]['db_id'], question=records[i]['question'],
                gold_sql=sql.strip(), difficulty=records[i].get('difficulty', 'unknown'),
                source_official_matches=source_matches, selected_sql_parse_error=parse_error,
                review_required=row.get('review_required'), review_reason=row.get('review_reason'),
                reason=row.get('reason'), decision=decision, selected_column=column if state == 'selected_by_review_decision' else 'official_sql',
                review_status=state, changed_from_official=sql.strip() != row['official_sql'].strip()))
        if len(result) != len(records):
            raise ValueError('Review/official count mismatch')
    finally:
        workbook.close()
    if Path(output).exists():
        raise ValueError('Refusing to overwrite output')
    write_jsonl(output, result)
    write_json(Path(output).with_suffix('.manifest.json'), dict(source=Path(review).name, sha256=sha256(review),
        count=len(result), statuses=dict(Counter(r['review_status'] for r in result)),
        decisions=dict(Counter(r['decision'] or 'UNREVIEWED' for r in result))))
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--review', type=Path, required=True)
    p.add_argument('--official', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--dialect', choices=('sqlite', 'mysql', 'postgres'), default='sqlite')
    p.add_argument('--audit-source', action='store_true', help='Preserve and flag source differences and parse errors instead of approving them')
    a = p.parse_args()
    print(f'Exported {len(export(a.review, a.official, a.output, a.dialect, a.audit_source))} rows')


if __name__ == '__main__':
    main()
