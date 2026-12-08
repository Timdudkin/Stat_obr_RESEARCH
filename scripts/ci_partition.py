"""Pytest plugin: each process collects the full suite, then runs its disjoint shard."""
import json
import os
from pathlib import Path
import pytest


def partition(nodeids, workers):
    # Keep parametrized tests and module fixtures together; greedily balance modules.
    groups = {}
    for nodeid in nodeids:
        groups.setdefault(nodeid.split('::', 1)[0], []).append(nodeid)
    bins = [[] for _ in range(workers)]
    for _, members in sorted(groups.items(), key=lambda x: (-len(x[1]), x[0])):
        min(bins, key=len).extend(members)
    return bins


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    index = int(os.environ['STOBR_CI_SHARD'])
    workers = int(os.environ['STOBR_CI_WORKERS'])
    ids = [item.nodeid for item in items]
    assigned = set(partition(ids, workers)[index])
    selected = [item for item in items if item.nodeid in assigned]
    deselected = [item for item in items if item.nodeid not in assigned]
    Path(os.environ['STOBR_CI_MANIFEST']).write_text(json.dumps({'all': ids, 'selected': [i.nodeid for i in selected]}), encoding='utf-8')
    items[:] = selected
    config.hook.pytest_deselected(items=deselected)
