"""Two-sided Spearman test: exact labeled permutations, seeded Monte Carlo, asymptotic."""
import itertools
import math
from functools import lru_cache

import numpy as np
from scipy import stats

EXACT_MAX_N = 8
MONTE_CARLO_MAX_N = 500
RESAMPLES = 4999
SEED = 20261210


@lru_cache(maxsize=5)
def _permutations(n):
    return np.array(list(itertools.permutations(range(n))), dtype=np.intp)


def spearman_test(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.shape != y.shape or x.ndim != 1:
        raise ValueError('Ожидаются парные одномерные наблюдения')
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    n = len(x)
    if n < 3 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return float('nan'), float('nan'), {'p_method': 'undefined', 'n': n}
    # Twice-centered ranks are integers, including averaged tied ranks. Exact tail
    # comparisons therefore do not depend on a floating-point tolerance.
    a = (2 * stats.rankdata(x) - (n + 1)).astype(np.int64)
    b = (2 * stats.rankdata(y) - (n + 1)).astype(np.int64)
    obs = int(a @ b)
    rho = float(np.clip(obs / math.sqrt(int(a @ a) * int(b @ b)), -1, 1))
    if n <= EXACT_MAX_N:
        count = int(np.count_nonzero(np.abs(b[_permutations(n)] @ a) >= abs(obs)))
        total = math.factorial(n)
        return rho, count / total, {'p_method': 'exact_permutation', 'permutations': total, 'n': n}
    if n <= MONTE_CARLO_MAX_N:
        rng = np.random.default_rng(SEED)
        count = 0
        for start in range(0, RESAMPLES, 128):
            size = min(128, RESAMPLES - start)
            shuffled = rng.permuted(np.broadcast_to(b, (size, n)), axis=1)
            count += int(np.count_nonzero(np.abs(shuffled @ a) >= abs(obs)))
        return rho, (count + 1) / (RESAMPLES + 1), {'p_method': 'monte_carlo_permutation', 'permutations': RESAMPLES, 'seed': SEED, 'n': n}
    _, p = stats.spearmanr(x, y)
    return rho, float(p), {'p_method': 'asymptotic', 'n': n}


def describe_p(meta):
    method = meta['p_method']
    if method == 'exact_permutation':
        return f"p: точный двусторонний перестановочный тест ({meta['permutations']} перестановок)"
    if method == 'monte_carlo_permutation':
        return f"p: оценка Monte Carlo ({meta['permutations']} перестановок, seed={meta['seed']}, поправка +1); пограничные результаты требуют уточнения"
    if method == 'asymptotic':
        return 'p: асимптотическая двусторонняя оценка'
    return 'p не определено'
