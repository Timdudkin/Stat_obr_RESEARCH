"""Run complete pytest suite in isolated processes, verifying exact shard coverage."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SUITE = ['backend/tests', 'scripts/test_updates.py', 'scripts/test_ci_tools.py']


def verify_coverage(manifests):
    expected = manifests[0]['all']
    if not expected or len(expected) != len(set(expected)):
        raise ValueError('Empty or duplicate test collection')
    if any(m['all'] != expected for m in manifests):
        raise ValueError('Workers collected different tests')
    if Counter(x for m in manifests for x in m['selected']) != Counter(expected):
        raise ValueError('Incomplete or overlapping test shards')
    return len(expected)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--workers', type=int, choices=(1, 2), default=2)
    args = p.parse_args(); start = time.monotonic()
    # Avoid oversubscribing BLAS when two statistical test processes run at once.
    env = {**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1', 'PYTHONIOENCODING': 'utf-8'}
    if args.workers == 1:
        return subprocess.call([sys.executable, '-m', 'pytest', *SUITE, '--durations=15'], cwd=ROOT, env=env)
    with tempfile.TemporaryDirectory(prefix='stobr-ci-') as tmp:
        tmp = Path(tmp); processes = []; logs = []
        try:
            for i in range(args.workers):
                log = (tmp / f'{i}.log').open('wb'); logs.append(log)
                shard_env = {**env, 'PYTHONPATH': os.pathsep.join(filter(None, [str(ROOT/'scripts'), env.get('PYTHONPATH', '')])), 'STOBR_CI_SHARD': str(i), 'STOBR_CI_WORKERS': str(args.workers), 'STOBR_CI_MANIFEST': str(tmp/f'{i}.json')}
                processes.append(subprocess.Popen([sys.executable, '-m', 'pytest', '-p', 'ci_partition', *SUITE, '--durations=15', '--basetemp', str(tmp/f'pytest-{i}'), '-o', f'cache_dir={tmp/f"cache-{i}"}'], cwd=ROOT, env=shard_env, stdout=log, stderr=subprocess.STDOUT))
            codes = [proc.wait() for proc in processes]
        finally:
            for proc in processes:
                if proc.poll() is None: proc.kill(); proc.wait()
            for log in logs: log.close()
        for i in range(args.workers):
            print(f'\n--- Shard {i+1}/{args.workers} ---', flush=True)
            # CI consoles can use legacy Windows encodings.
            print((tmp/f'{i}.log').read_text(encoding='utf-8', errors='replace'), flush=True)
        if any(codes): return 1
        count = verify_coverage([json.loads((tmp/f'{i}.json').read_text(encoding='utf-8')) for i in range(args.workers)])
        print(f'All {count} collected test items assigned exactly once; elapsed {time.monotonic()-start:.2f}s', flush=True)
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    raise SystemExit(main())
