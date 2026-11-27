"""Constructed loop fixture: real SQLite execution, prerecorded model judgments."""
from pathlib import Path
import sqlite3

from prove.database import Database
from prove.pipeline import repair
from prove.replay import replay_client
from prove.runtime.storage import write_json


def run_demo(output):
    output = Path(output)
    if output.exists():
        raise ValueError('Demo output exists; choose a new directory')
    output.mkdir(parents=True)
    path = output/'demo.sqlite'
    with sqlite3.connect(path) as con:
        con.executescript('CREATE TABLE Highschooler(ID INTEGER PRIMARY KEY, name TEXT);'
            'CREATE TABLE Friend(student_id INTEGER, friend_id INTEGER);'
            "INSERT INTO Highschooler VALUES (1,'John'),(2,'Brittany'),(3,'Alice'),(4,'Bob');"
            'INSERT INTO Friend VALUES (3,4),(4,3);')
    before = 'SELECT T1.name, COUNT(*) FROM Highschooler AS T1 JOIN Friend AS T2 ON T1.ID = T2.student_id GROUP BY T1.ID'
    join_only = before.replace(' JOIN ', ' LEFT JOIN ')
    after = join_only.replace('COUNT(*)', 'COUNT(T2.student_id)')
    question = 'What are the names of the high schoolers and how many friends does each have?'
    def proposal(sql):
        return dict(action=dict(kind='propose', probes=[], unit=dict(sql=sql,
            requirement_quote='how many friends does each have', original_defect='Students with zero friends are omitted',
            dependency='Retain all students and count only matching friend keys', preserve=['Existing friend counts', 'One row per student'])))
    def review(packet):
        accepted = packet['after'] == after
        judgment = 'supported' if accepted else 'refuted'
        return dict(sql_id=packet['sql_id'], original_defect='supported', coverage=judgment,
            preservation=judgment, complete=accepted, probes=[],
            reason='Linked join/count repair' if accepted else 'COUNT(*) counts the unmatched row as one friend',
            checks=[dict(aspect=k, verdict=judgment, basis='task', references=[],
                         reason='Count matching friend keys while retaining every student') for k in packet['changes']])
    answers = [dict(requirements=[dict(quote='how many friends does each have',
        meaning='Return a friend count for every student, including zero', aspect='aggregation', ambiguous=False)]),
        proposal(join_only), review, proposal(after), review]
    client, transport = replay_client(answers)
    db = Database(path, max_calls=30)
    result = repair(dict(qid=0, db_id='demo', question=question, candidate_sql=before, context={}), db, client)
    rows = db.execute(result['final_sql'])['rows']
    assert result['final_sql'] == after and result['status'] == 'verified'
    assert sorted(rows) == [('Alice', 1), ('Bob', 1), ('Brittany', 0), ('John', 0)]
    assert any(e.get('reason') == 'refuted' for e in result['trace'])
    write_json(output/'case.json', result)
    summary = dict(kind='constructed_offline_loop_fixture', model_requests_sent=0,
                   replayed_http_calls=len(transport.requests), status=result['status'], rows=rows,
                   limitation='Recorded judgments exercise control flow; they do not validate model semantic accuracy.')
    write_json(output/'summary.json', summary)
    return summary
