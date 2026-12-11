"""Read-only inventory of legacy snapshots and reports; no dataset values leave disk."""
import argparse
import json
from pathlib import Path
import sqlite3


def inspect(root):
    path = Path(root).resolve() / 'workspace.sqlite3'
    if not path.is_file():
        raise FileNotFoundError('workspace.sqlite3 not found')
    with sqlite3.connect(path.as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        versions = [dict(r) for r in db.execute("SELECT dataset_id, number, format FROM versions WHERE format='json-table' ORDER BY dataset_id,number")]
        # Every existing import may have been rounded before the snapshot. The
        # metadata alone cannot identify which actually was corrupted.
        datasets = [dict(r) for r in db.execute('SELECT id, project_id, current_version FROM datasets ORDER BY id')]
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {}
        for table in ('wf_runs','research_reports','stat_design_runs'):
            if table in tables:
                counts[table] = db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
    return {'legacy_json_snapshots_to_review': versions, 'datasets_to_compare_with_original': datasets,
            'historical_results_counts_to_review': counts,
            'warning':'Candidates only; no automatic diagnosis, recalculation or data modification. Review historic small-n Spearman results and original IDs/measurements.'}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace')
    args=parser.parse_args()
    print(json.dumps(inspect(args.workspace), ensure_ascii=False, indent=2))
