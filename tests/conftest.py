"""Shared test fixtures; generated outputs stay inside pytest temporary folders."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path):
    """Expose prepared inputs while isolating pipeline outputs."""
    for name in ('configs', 'data', 'evaluation'):
        (tmp_path/name).symlink_to(ROOT/name, target_is_directory=True)
    return tmp_path


@pytest.fixture
def prepared_databases(request):
    """Explicitly gate only the database snapshots required by this test."""
    marker = request.node.get_closest_marker('integration')
    if marker is None:
        return
    from prove.data import benchmark, load_items
    datasets = marker.args
    if not datasets:
        datasets = (request.node.callspec.params['dataset'],)
    for dataset in datasets:
        config = benchmark(ROOT, dataset)
        for item in load_items(config['tasks'], config['candidates']):
            name = item['db_id']
            path = config['db_root']/name/(name+'.sqlite')
            if not path.is_file():
                pytest.skip(f'{dataset}: prepare publisher databases first (prove prepare-data --dataset {dataset} --from <release>); missing {name}')


def pytest_collection_modifyitems(items):
    for item in items:
        if item.get_closest_marker('integration') is not None:
            item.fixturenames.append('prepared_databases')
