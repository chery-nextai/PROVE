import importlib.util
import json
from pathlib import Path
import pytest
import openpyxl

spec = importlib.util.spec_from_file_location('chery_export', Path(__file__).resolve().parents[2]/'scripts/export_chery.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def inputs(tmp_path, official_sql='SELECT 1', question='Question', decision='official', human=None):
    gold=tmp_path/'official.jsonl'
    gold.write_text(json.dumps(dict(qid=0,db_id='db',question='Question',gold_sql='SELECT 1',difficulty='easy'))+'\n')
    wb=openpyxl.Workbook();ws=wb.active;ws.title='gold_review'
    ws.append(['qid','db_id','question','decision','official_sql','human_sql','review_required'])
    ws.append([0,'db',question,decision,official_sql,human,True])
    ws.cell(8,1).value=None
    review=tmp_path/'review.xlsx';wb.save(review)
    return review,gold,tmp_path/'result.jsonl'


def test_blank_format_rows_and_missing_custom_are_explicit(tmp_path):
    review,gold,out=inputs(tmp_path,decision='custom')
    rows=mod.export(review,gold,out)
    assert len(rows)==1
    assert rows[0]['review_status']=='custom_missing_official_fallback'
    assert rows[0]['review_required'] is True
    assert rows[0]['difficulty']=='easy'


@pytest.mark.parametrize('kwargs', [dict(official_sql='SELECT 2'),dict(question='Wrong question')])
def test_reject_misaligned_workbook_content(tmp_path,kwargs):
    review,gold,out=inputs(tmp_path,**kwargs)
    with pytest.raises(ValueError,match='mismatch'):
        mod.export(review,gold,out)
    assert not out.exists()


def test_quote_whitespace_is_not_silently_normalized(tmp_path):
    review,gold,out=inputs(tmp_path,official_sql="SELECT 'a  b'")
    gold.write_text(json.dumps(dict(qid=0,db_id='db',question='Question',gold_sql="SELECT 'a b'"))+'\n')
    with pytest.raises(ValueError,match='mismatch'):
        mod.export(review,gold,out)


def test_audit_mode_preserves_but_does_not_approve_source_difference(tmp_path):
    review,gold,out=inputs(tmp_path,official_sql='SELECT 2')
    rows=mod.export(review,gold,out,audit_source=True)
    assert rows[0]['gold_sql']=='SELECT 2'
    assert rows[0]['source_official_matches'] is False


def test_selected_write_query_is_rejected(tmp_path):
    review,gold,out=inputs(tmp_path,decision='custom',human='DELETE FROM students')
    with pytest.raises(ValueError,match='read query'):
        mod.export(review,gold,out)
    assert not out.exists()
