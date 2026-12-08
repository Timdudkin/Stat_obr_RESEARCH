"""Workflow 2.6: transparent branch-to-branch descriptive comparisons.

This module does not choose the 'best' statistical result, pool p-values, or
assert that an observed difference between branch estimates is significant.
It compares compatible outcomes derived from exactly the same pinned sources.
Only aggregated metrics are returned; source rows and identifiers are excluded.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any


def _roots(node_id: str, index: dict, seen=None):
    seen = set() if seen is None else seen
    if node_id in seen:
        return set()
    seen.add(node_id)
    node = index[node_id]
    if node['kind'] == 'source':
        c = node['config']
        return {(c.get('dataset_id'), c.get('version'))}
    out = set()
    for parent in node['inputs']:
        out.update(_roots(parent, index, seen))
    return out


def compare_branches(spec: dict, summaries: list[dict]) -> dict:
    """Compare only identically configured statistics sharing pinned source(s)."""
    index = {n['id']: n for n in spec['nodes']}
    summaries_by_id = {r['node_id']: r for r in summaries}
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for node in spec['nodes']:
        kind, cfg = node['kind'], node['config']
        r = summaries_by_id.get(node['id'], {})
        if kind not in ('describe', 'welch', 'paired', 'correlation'):
            continue
        roots = tuple(sorted(_roots(node['id'], index)))
        if not roots:
            continue
        common = {'node_id': node['id'], 'label': node['label'], 'rows': r.get('rows')}
        if kind == 'describe':
            for row in r.get('statistics', []):
                metric = row['column']
                key = (kind, metric, roots)
                grouped[key].append({**common, 'n': row.get('n'),
                    'missing': row.get('missing'), 'estimate': row.get('mean'),
                    'sd': row.get('sd'), 'p_value': None, 'estimate_label': 'Среднее'})
        elif kind == 'correlation':
            stat = r.get('statistics') or {}
            metric = f"{cfg.get('method', 'pearson')}: {cfg.get('x')} × {cfg.get('y')} · ID={cfg.get('subject') or 'не проверен'}"
            key = (kind, metric, roots)
            grouped[key].append({**common, 'n': stat.get('n'),
                'missing': stat.get('missing_pairs'), 'estimate': stat.get('coefficient'),
                'sd': None, 'p_value': stat.get('p_value'), 'estimate_label': 'Корреляция'})
        else:
            stat = r.get('statistics') or {}
            metric = f"{cfg.get('outcome')} · {cfg.get('condition')}: {cfg.get('level_a')} → {cfg.get('level_b')} · ID={cfg.get('subject') or 'не проверен'} · α={cfg.get('alpha', .05)}"
            key = (kind, metric, roots)
            result = stat.get('result') or {}
            grouped[key].append({**common, 'n': result.get('n_pairs') if kind=='paired' else (result.get('n_a',0)+result.get('n_b',0) or None),
                'missing': None, 'estimate': result.get('difference_b_minus_a'),
                'sd': None, 'p_value': result.get('p_value'), 'estimate_label': 'Разница B − A'})
    comparable = []
    for (kind, metric, sources), rows in grouped.items():
        if len(rows) < 2:
            continue
        # More than 12 comparable branches would make the presentation misleading.
        comparable.append({'kind': kind, 'metric': metric, 'source_count': len(sources),
            'scenarios': rows[:12], 'truncated': len(rows)>12})
    return {'groups': comparable[:16],
            'notice': 'Описательное сопоставление сценариев, не проверка различия эффектов. '
                      'Нельзя выбирать модель только по меньшему p-value; '
                      'состав выборок и правила исключений должны быть обоснованы заранее.',
            'truncated': len(comparable)>16}
