"""Official scoring functions with isolated imports and bounded read-only SQLite I/O.

Upstream files remain unchanged. Only database enumeration/execution is injected;
SQL preprocessing and result comparison are executed by the upstream functions.
"""
import ast
from contextlib import closing
from functools import lru_cache
import math
from pathlib import Path
import sqlite3
import sys
import time
from types import FunctionType, SimpleNamespace, ModuleType
import warnings
from sqlparse.exceptions import SQLParseError

from func_timeout import func_timeout, FunctionTimedOut

VENDOR = Path(__file__).parent/'vendor'


@lru_cache(maxsize=1)
def spider_module():
    """Isolate upstream's bare import; never mutate sys.path/sys.modules."""
    parser = ModuleType('_prove_spider_parse')
    module = ModuleType('_prove_spider_exec')
    with warnings.catch_warnings():
        # Keep old upstream regex source byte-identical on newer Python versions.
        warnings.simplefilter('ignore', SyntaxWarning)
        path = VENDOR/'spider/parse.py'
        exec(compile(path.read_text(),str(path),'exec'),parser.__dict__)
        path = VENDOR/'spider/exec_eval.py'
        tree = ast.parse(path.read_text())
        tree.body = [n for n in tree.body if not (isinstance(n,ast.ImportFrom) and n.module=='parse')]
        module.__dict__.update(get_all_preds_for_execution=parser.get_all_preds_for_execution,
                               remove_distinct=parser.remove_distinct)
        exec(compile(tree,str(path),'exec'),module.__dict__)
    return module


@lru_cache(maxsize=1)
def bird_functions():
    """Compile exact upstream EX functions; do not import unrelated server clients."""
    path = VENDOR/'bird/evaluation_ex.py'
    tree = ast.parse(path.read_text())
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                and node.name in {'calculate_ex', 'execute_model'}]
    if len(selected) != 2:
        raise ValueError('Unexpected BIRD upstream scoring functions')
    namespace = dict(sys=sys, func_timeout=func_timeout, FunctionTimedOut=FunctionTimedOut)
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace


def bind(function, **overrides):
    return FunctionType(function.__code__, {**function.__globals__, **overrides},
                        function.__name__, function.__defaults__, function.__closure__)


class ReadOnlyExecution:
    def __init__(self, timeout, row_limit=None, ignore_utf8=False):
        self.timeout, self.row_limit, self.ignore_utf8 = timeout, row_limit, ignore_utf8
        self.log = []

    def execute(self, path, sql, role):
        started = time.monotonic()
        result = dict(database=str(path), role=role)
        rows = []
        try:
            path = Path(path)
            if not path.is_file():
                raise FileNotFoundError('Database file missing')
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1', uri=True)) as con:
                if self.ignore_utf8:
                    con.text_factory = lambda b: b.decode('utf-8', errors='ignore')
                con.execute('PRAGMA query_only=ON')
                allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                           sqlite3.SQLITE_RECURSIVE}
                def authorize(action, first, second, *unused):
                    if action == sqlite3.SQLITE_FUNCTION and str(second).lower() in {'load_extension','writefile','readfile'}:
                        return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY
                con.set_authorizer(authorize)
                con.set_progress_handler(lambda: time.monotonic()-started >= self.timeout, 1000)
                cursor = con.execute(sql)
                rows = cursor.fetchall() if self.row_limit is None else cursor.fetchmany(self.row_limit+1)
                result.update(status='ok', row_count=len(rows))
                if self.row_limit is not None and len(rows) > self.row_limit:
                    result.update(status='row_limit')
        except (sqlite3.Error, UnicodeError, FileNotFoundError) as exc:
            result.update(status='infrastructure_error' if isinstance(exc, FileNotFoundError)
                          else 'timeout' if time.monotonic()-started >= self.timeout else 'error', error=str(exc))
        result['seconds'] = time.monotonic()-started
        self.log.append(result)
        return result, rows


def evaluate_pair(family, databases, prediction, gold, *, timeout=None, row_limit=None,
                  keep_distinct=False):
    """Score one SQL pair; upstream semantics, explicit databases, no value plugging."""
    if family not in {'spider','bird'}:
        raise ValueError('Unknown evaluation family: '+family)
    paths = [Path(p).resolve() for p in databases]
    if not paths or len(set(paths)) != len(paths) or (family == 'bird' and len(paths) != 1):
        raise ValueError('Expected explicit unique database paths (one database for BIRD)')
    timeout = timeout if timeout is not None else (60 if family == 'spider' else 30)
    if not math.isfinite(timeout) or timeout <= 0 or (row_limit is not None and row_limit < 1):
        raise ValueError('Timeout and optional row limit must be positive')
    io = ReadOnlyExecution(timeout, row_limit, ignore_utf8=family == 'spider')
    started = time.monotonic()
    upstream = spider_module() if family == 'spider' else None
    # Validate all gold databases, including ones an incorrect prediction would skip.
    gold_sql = upstream.postprocess(gold) if upstream else gold
    if upstream and not keep_distinct:
        gold_sql = upstream.remove_distinct(gold_sql)
    if upstream:
        gold_sql = upstream.replace_cur_year(gold_sql)
    cache = {}
    for path in paths:
        result, rows = io.execute(path, gold_sql, 'gold')
        if result['status'] != 'ok':
            return dict(correct=None, status='infrastructure_error' if result['status']=='infrastructure_error'
                        else 'gold_error', prediction_status='not_run', executions=io.log, db_calls=len(io.log))
        cache[str(path)] = rows
    if not prediction.strip():
        return dict(correct=False,status='ok',prediction_status='empty',executions=io.log,db_calls=len(io.log))
    processing_error = None
    outer_timeout = False
    if family == 'spider':
        # Upstream alternates gold/prediction; cache reads need a separate counter.
        calls = 0
        async def alternating_execute(path, sql):
            nonlocal calls
            calls += 1
            if calls % 2:
                return 'result', cache[str(path)]
            result, rows = io.execute(path, upstream.replace_cur_year(sql), 'prediction')
            return ('result', rows) if result['status']=='ok' else ('exception', RuntimeError(result['status']))
        # Preserve the official loop but enumerate the frozen list, not ambient files.
        file_api = SimpleNamespace(path=SimpleNamespace(dirname=lambda _: '', join=lambda _, name: name),
                                   listdir=lambda _: [str(p) for p in paths])
        score = bind(upstream.eval_exec_match, os=file_api, exec_on_db=alternating_execute)
        try:
            correct = bool(score(str(paths[0]), prediction, gold, False, keep_distinct, False))
        except (IndexError,ValueError,SQLParseError) as exc:
            correct,processing_error = False,str(exc)
    else:
        functions = bird_functions()
        def execute_sql(predicted, truth, path, dialect, calculate):
            result, rows = io.execute(path, predicted, 'prediction')
            if result['status'] != 'ok':
                raise RuntimeError(result['status'])
            # Gold has been fully executed and validated above.
            return calculate(rows, cache[str(path)])
        def timed_call(seconds, function, args):
            nonlocal outer_timeout
            try:
                return func_timeout(seconds,function,args=args)
            except FunctionTimedOut:
                outer_timeout = True
                raise
        score = bind(functions['execute_model'], execute_sql=execute_sql,func_timeout=timed_call)
        # BIRD's official timeout applies to the pair, including gold execution.
        remaining = timeout-(time.monotonic()-started)
        io.timeout = max(remaining, .000001)
        outer_timeout = remaining<=0
        correct = False if outer_timeout else bool(score(prediction, gold, str(paths[0]), 0, remaining, 'SQLite')['res'])
    predicted = [r['status'] for r in io.log if r['role']=='prediction']
    if not predicted:
        predicted = ['error' if processing_error is not None else 'timeout']
    if outer_timeout:
        predicted = ['timeout']
    unavailable = any(s in {'row_limit','infrastructure_error'} for s in predicted)
    return dict(correct=None if unavailable else correct,
                status='infrastructure_error' if 'infrastructure_error' in predicted else 'resource_limit' if unavailable else 'ok',
                prediction_status=next((s for s in predicted if s!='ok'),'ok'), executions=io.log, db_calls=len(io.log))
