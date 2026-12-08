"""Conservative PR artifact reuse. Any missing evidence causes a full verification.
Only run the reuse path in the owner-triggered release workflow with read-only credentials.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

ARCHIVE = 'Stat_obr_Research_Lab.zip'
CHECKSUM = ARCHIVE + '.sha256'
EVIDENCE = 'ci-evidence.json'
FILES = {ARCHIVE, CHECKSUM, EVIDENCE}
WORKFLOW = '.github/workflows/release.yml'
TRUSTED = [WORKFLOW, 'scripts/ci_reuse.py', 'scripts/ci_parallel.py', 'scripts/ci_partition.py']
OS_NAMES = {f'verify ({name}-latest)' for name in ('ubuntu', 'windows', 'macos')}
REQUIRED_STEPS = {'Backend and updater tests', 'Build release archive', 'Packaged server, upgrade and rollback'}
HEX = re.compile(r'[0-9a-f]{40}')


def require(condition, reason):
    if not condition: raise ValueError(reason)


def sha256(data): return hashlib.sha256(data).hexdigest()


def git(*args): return subprocess.check_output(['git', *args], text=True).strip()


def api(repo, path, binary=False):
    data = subprocess.check_output(['gh', 'api', f'repos/{repo}/{path}'], timeout=45)
    return data if binary else json.loads(data)


def write_evidence(directory):
    d = Path(directory); commit = git('rev-parse', 'HEAD'); tree = git('rev-parse', 'HEAD^{tree}')
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
    pr = event['pull_request']
    evidence = {'schema': 1, 'run_id': int(os.environ['GITHUB_RUN_ID']), 'attempt': int(os.environ['GITHUB_RUN_ATTEMPT']), 'pr': int(pr['number']), 'head': pr['head']['sha'], 'base': pr['base']['sha'], 'commit': commit, 'tree': tree, 'archive_sha256': sha256((d/ARCHIVE).read_bytes()), 'python': subprocess.check_output(['python','--version'], text=True).strip(), 'node': subprocess.check_output(['node','--version'], text=True).strip(), 'pip_freeze': subprocess.check_output(['python','-m','pip','freeze'], text=True).splitlines(), 'npm_tree': json.loads(subprocess.check_output(['npm','ls','--json','--all'], cwd='frontend', text=True))}
    (d/EVIDENCE).write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')


def eligible_run(run, repo, head, pr_number):
    return (run.get('event') == 'pull_request' and run.get('status') == 'completed' and run.get('conclusion') == 'success' and run.get('head_sha') == head and run.get('path') == WORKFLOW and run.get('run_attempt') == 1 and (run.get('head_repository') or {}).get('full_name') == repo and (not run.get('pull_requests') or any(p.get('number') == pr_number for p in run['pull_requests'])))


def validate_jobs(jobs):
    require(len(jobs) == 5 and len({j['name'] for j in jobs}) == 5, 'Unexpected PR job set')
    by_name = {j['name']: j for j in jobs}
    require(set(by_name) == OS_NAMES | {'resolve', 'release'}, 'Incomplete platform matrix')
    require(by_name['resolve']['conclusion'] == 'success' and by_name['release']['conclusion'] == 'skipped', 'Unexpected PR gate state')
    for name in OS_NAMES:
        job = by_name[name]
        require(job['conclusion'] == 'success', f'{name} not successful')
        passed = {s['name'] for s in job.get('steps', []) if s.get('conclusion') == 'success'}
        require(REQUIRED_STEPS <= passed, f'{name} missing successful checks')
    require({'Record exact PR build evidence', 'Retain tested Ubuntu package'} <= {s['name'] for s in by_name['verify (ubuntu-latest)']['steps'] if s.get('conclusion') == 'success'}, 'Missing Ubuntu artifact/evidence step')


def validate_evidence(e, run_id, pr, base, head, tree, tested_commit, archive, checksum):
    require(e.get('schema') == 1 and e.get('run_id') == run_id and e.get('attempt') == 1 and e.get('pr') == pr, 'Evidence source mismatch')
    require(e.get('base') == base and e.get('head') == head and e.get('tree') == tree, 'Source tree mismatch')
    require(HEX.fullmatch(e.get('commit', '')) and tested_commit.get('sha') == e['commit'], 'Tested commit mismatch')
    require(tested_commit.get('tree', {}).get('sha') == tree and [p['sha'] for p in tested_commit.get('parents', [])] == [base, head], 'GitHub merge tree/parents mismatch')
    h = sha256(archive)
    require(e.get('archive_sha256') == h and checksum.decode('ascii').strip() == f'{h}  {ARCHIVE}', 'Archive checksum mismatch')
    require(bool(e.get('pip_freeze')) and bool(e.get('npm_tree')) and bool(e.get('python')) and bool(e.get('node')), 'Missing build environment evidence')


def reuse(repo, target, output):
    require(HEX.fullmatch(target), 'Invalid release SHA')
    parents = git('show', '-s', '--format=%P', target).split()
    require(len(parents) == 2, 'Only normal merge commits qualify (squash/rebase uses full CI)')
    base, head = parents; tree = git('rev-parse', f'{target}^{{tree}}')
    # The previously approved main must already contain this exact gate implementation.
    require(subprocess.run(['git','diff','--quiet',base,target,'--',*TRUSTED]).returncode == 0, 'CI gate changed since base; full CI required')
    require(git('rev-parse','HEAD^{tree}') == tree, 'Release checkout tree mismatch')
    prs = api(repo, f'commits/{head}/pulls?per_page=100')
    prs = [p for p in prs if p.get('merged_at') and p.get('merge_commit_sha') == target and p.get('base',{}).get('ref') == 'main' and p.get('head',{}).get('sha') == head and (p.get('head',{}).get('repo') or {}).get('full_name') == repo]
    require(len(prs) == 1, 'No unique merged same-repository PR')
    pr = prs[0]['number']
    runs = api(repo, f'actions/workflows/release.yml/runs?event=pull_request&head_sha={head}&status=success&per_page=100')['workflow_runs']
    # GitHub can omit pull_requests on historical runs; the merged PR endpoint,
    # exact head SHA, recorded event number and GitHub merge parents independently bind it.
    for run in runs:
        if not eligible_run(run, repo, head, pr): continue
        try:
            rid = run['id']; validate_jobs(api(repo, f'actions/runs/{rid}/jobs?per_page=100')['jobs'])
            artifacts = api(repo, f'actions/runs/{rid}/artifacts?per_page=100')['artifacts']
            matches = [a for a in artifacts if a['name'] == 'verified-release' and not a['expired']]
            require(len(matches) == 1 and 0 < matches[0]['size_in_bytes'] <= 100_000_000, 'Artifact missing, ambiguous or oversized')
            a = matches[0]; blob = api(repo, f'actions/artifacts/{a["id"]}/zip', binary=True)
            require(len(blob) <= 100_000_000 and a.get('digest') == 'sha256:'+sha256(blob), 'Artifact digest unavailable or inconsistent')
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                require(len(z.infolist()) == len(FILES) and set(z.namelist()) == FILES and sum(i.file_size for i in z.infolist()) <= 100_000_000, 'Unexpected artifact files')
                archive, checksum, evidence = (z.read(n) for n in (ARCHIVE, CHECKSUM, EVIDENCE))
            e = json.loads(evidence); require(HEX.fullmatch(e.get('commit','')), 'Invalid tested commit SHA')
            tested = api(repo, f'git/commits/{e["commit"]}')
            validate_evidence(e,rid,pr,base,head,tree,tested,archive,checksum)
            # Version and repository must also agree with the exact release checkout.
            expected = json.loads(Path('version.json').read_text(encoding='utf-8'))
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                require(json.loads(z.read('version.json')) == expected, 'Packaged version mismatch')
            output.mkdir(parents=True, exist_ok=True)
            for name,data in [(ARCHIVE,archive),(CHECKSUM,checksum),(EVIDENCE,evidence)]: (output/name).write_bytes(data)
            print(f'Reusing verified PR #{pr}, run {rid}, tree {tree}')
            return True
        except Exception as exc:
            print(f'PR run {run.get("id")} not eligible: {exc}')
    return False


def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='cmd',required=True); w=sub.add_parser('record'); w.add_argument('directory'); r=sub.add_parser('reuse'); r.add_argument('repository'); r.add_argument('target'); r.add_argument('output',type=Path); a=p.parse_args()
    if a.cmd == 'record': write_evidence(a.directory); return
    try: found = reuse(a.repository,a.target,a.output)
    except Exception as exc: print(f'Full CI fallback: {exc}'); found = False
    if not found:
        # Never leave a partial candidate available for publication.
        for name in FILES: (a.output/name).unlink(missing_ok=True)
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f: f.write(f'reuse={str(found).lower()}\n')


if __name__ == '__main__': main()
