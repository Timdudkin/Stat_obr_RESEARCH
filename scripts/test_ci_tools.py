"""Regression checks for the CI gate itself, without GitHub/network calls."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ci_parallel as parallel
import ci_partition as partition
import ci_reuse as reuse


def test_partition_covers_all_and_keeps_modules_together():
    ids=['a.py::test_a','a.py::test_b','b.py::test_c','c.py::test_d','c.py::test_e']
    shards=partition.partition(ids,2)
    assert parallel.verify_coverage([{'all':ids,'selected':s} for s in shards])==5
    assert all(len({i for i,s in enumerate(shards) if any(x.startswith(m+'::') for x in s)})==1 for m in ['a.py','b.py','c.py'])

@pytest.mark.parametrize('shards',[[['a'],['a']], [['a'],[]], [['a'],['b','c']]])
def test_coverage_rejects_duplicates_missing_and_extra(shards):
    with pytest.raises(ValueError): parallel.verify_coverage([{'all':['a','b'],'selected':s} for s in shards])


def test_collection_disagreement_rejected():
    with pytest.raises(ValueError): parallel.verify_coverage([{'all':['a','b'],'selected':['a']},{'all':['b','a'],'selected':['b']}])


def sample_run():
    return {'event':'pull_request','status':'completed','conclusion':'success','head_sha':'b'*40,'path':reuse.WORKFLOW,'run_attempt':1,'head_repository':{'full_name':'owner/repo'},'pull_requests':[{'number':7}]}

@pytest.mark.parametrize('key,value',[('conclusion','failure'),('event','push'),('head_sha','c'*40),('run_attempt',2),('path','other.yml'),('head_repository',{'full_name':'fork/repo'}),('pull_requests',[{'number':8}])])
def test_reuse_rejects_wrong_run(key,value):
    r=sample_run(); assert reuse.eligible_run(r,'owner/repo','b'*40,7); r[key]=value
    assert not reuse.eligible_run(r,'owner/repo','b'*40,7)


def sample_jobs():
    return [{'name':'resolve','conclusion':'success'},{'name':'release','conclusion':'skipped'}]+[{'name':n,'conclusion':'success','steps':[{'name':s,'conclusion':'success'} for s in sorted(reuse.REQUIRED_STEPS|({'Retain tested Ubuntu package','Record exact PR build evidence'} if 'ubuntu' in n else set()))]} for n in sorted(reuse.OS_NAMES)]

@pytest.mark.parametrize('failure',['missing','failed','skipped_step','artifact'])
def test_reuse_rejects_incomplete_jobs(failure):
    jobs=sample_jobs(); reuse.validate_jobs(jobs)
    if failure=='missing': jobs.pop()
    elif failure=='failed': jobs[-1]['conclusion']='failure'
    elif failure=='skipped_step': jobs[-1]['steps'][0]['conclusion']='skipped'
    else:
        j=next(j for j in jobs if 'ubuntu' in j['name']); next(s for s in j['steps'] if s['name']=='Retain tested Ubuntu package')['conclusion']='skipped'
    with pytest.raises(ValueError): reuse.validate_jobs(jobs)


def evidence():
    data=b'archive'; base='a'*40; head='b'*40; tree='c'*40; tested='d'*40; h=reuse.sha256(data)
    e={'schema':1,'run_id':99,'attempt':1,'pr':7,'head':head,'base':base,'tree':tree,'commit':tested,'archive_sha256':h,'python':'3.12','node':'22','pip_freeze':['x==1'],'npm_tree':{'name':'x'}}
    commit={'sha':tested,'tree':{'sha':tree},'parents':[{'sha':base},{'sha':head}]}
    return e,commit,data,(h+'  '+reuse.ARCHIVE+'\n').encode()

@pytest.mark.parametrize('failure',[None,'tree','head','base','run_id','pr','attempt','archive','commit_tree','commit_parents','checksum','env'])
def test_reuse_evidence_exact_match(failure):
    e,c,a,h=evidence()
    if failure in ('tree','head','base'): e[failure]='e'*40
    elif failure in ('run_id','pr','attempt'): e[failure]=2
    elif failure=='archive': a+=b'corrupt'
    elif failure=='commit_tree': c['tree']['sha']='e'*40
    elif failure=='commit_parents': c['parents'].reverse()
    elif failure=='checksum': h=b'bad'
    elif failure=='env': e['pip_freeze']=[]
    args=(e,99,7,'a'*40,'b'*40,'c'*40,c,a,h)
    if failure:
        with pytest.raises(ValueError): reuse.validate_evidence(*args)
    else: reuse.validate_evidence(*args)


def test_github_can_omit_pr_association_after_merge():
    r=sample_run(); r['pull_requests']=[]
    assert reuse.eligible_run(r,'owner/repo','b'*40,7)


@pytest.mark.parametrize('mode',['valid','wrong_tree','corrupt_artifact','missing_job','expired','gate_changed'])
def test_complete_reuse_gate_with_mocked_github(tmp_path,monkeypatch,mode):
    import io,json,zipfile,subprocess
    base,head,tree,target,tested='a'*40,'b'*40,'c'*40,'e'*40,'d'*40
    repo='owner/repo'; cfg={'version':'2.10.1','repository':repo,'update_protocol':1}
    monkeypatch.chdir(tmp_path); Path('version.json').write_text(json.dumps(cfg))
    payload=io.BytesIO()
    with zipfile.ZipFile(payload,'w') as z: z.writestr('version.json',json.dumps(cfg))
    archive=payload.getvalue(); h=reuse.sha256(archive)
    e,c,_,_=evidence(); e['archive_sha256']=h
    if mode=='wrong_tree': c['tree']['sha']='f'*40
    outer=io.BytesIO()
    with zipfile.ZipFile(outer,'w') as z:
        z.writestr(reuse.ARCHIVE,archive);z.writestr(reuse.CHECKSUM,h+'  '+reuse.ARCHIVE+'\n');z.writestr(reuse.EVIDENCE,json.dumps(e))
    blob=outer.getvalue(); run={**sample_run(),'id':99,'pull_requests':[]}
    jobs=sample_jobs()
    if mode=='missing_job': jobs.pop()
    artifact={'id':123,'name':'verified-release','expired':mode=='expired','size_in_bytes':len(blob),'digest':'sha256:'+reuse.sha256(blob)}
    endpoints={f'commits/{head}/pulls?per_page=100':[{'number':7,'merged_at':'now','merge_commit_sha':target,'base':{'ref':'main'},'head':{'sha':head,'repo':{'full_name':repo}}}],f'actions/workflows/release.yml/runs?event=pull_request&head_sha={head}&status=success&per_page=100':{'workflow_runs':[run]},'actions/runs/99/jobs?per_page=100':{'jobs':jobs},'actions/runs/99/artifacts?per_page=100':{'artifacts':[artifact]},'actions/artifacts/123/zip':blob if mode!='corrupt_artifact' else blob+b'tamper',f'git/commits/{tested}':c}
    monkeypatch.setattr(reuse,'api',lambda repo,path,binary=False:endpoints[path])
    monkeypatch.setattr(reuse,'git',lambda *args:base+' '+head if args[0]=='show' else tree)
    monkeypatch.setattr(reuse.subprocess,'run',lambda *a,**k:subprocess.CompletedProcess(a,1 if mode=='gate_changed' else 0))
    dest=tmp_path/'release'
    if mode=='gate_changed':
        with pytest.raises(ValueError): reuse.reuse(repo,target,dest)
    else: assert reuse.reuse(repo,target,dest)==(mode=='valid')
    if mode=='valid': assert (dest/reuse.ARCHIVE).read_bytes()==archive
    else: assert not dest.exists()
