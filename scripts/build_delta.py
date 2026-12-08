"""Produce a bounded differential package from two release archives."""
import argparse, hashlib, json, sys, tempfile, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from update_manager import allowed_path,digest,DELTA,DELTA_CHECKSUM,MAX_EXPANDED,MAX_ARCHIVE,unpack,apply_delta

def files(z):
    result={}; total=0
    for i in z.infolist():
        if i.is_dir(): continue
        if not allowed_path(i.filename) or i.filename in result: raise ValueError('Unexpected source package path')
        total+=i.file_size
        if total>MAX_EXPANDED: raise ValueError('Package too large')
        data=z.read(i); result[i.filename]=(len(data),hashlib.sha256(data).hexdigest())
    return result

def build(base,target,out):
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(base) as old,zipfile.ZipFile(target) as new:
        previous=files(old); current=files(new); manifest={}
        with zipfile.ZipFile(out/DELTA,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name,(size,h) in current.items():
                changed=previous.get(name)!=(size,h)
                manifest[name]={'size':size,'sha256':h,'changed':changed}
                if changed:z.writestr('files/'+name,new.read(name))
            z.writestr('manifest.json',json.dumps(manifest,separators=(',',':')))
    if (out/DELTA).stat().st_size>=min(target.stat().st_size,MAX_ARCHIVE):
        (out/DELTA).unlink(); return False
    # Verify reconstruction from the exact base, including removed files.
    with tempfile.TemporaryDirectory() as directory:
        d=Path(directory); previous_tree=d/'base'; target_tree=d/'target'; previous_tree.mkdir(); target_tree.mkdir()
        unpack(base,previous_tree); apply_delta(out/DELTA,previous_tree,target_tree)
        rebuilt={p.relative_to(target_tree).as_posix():(p.stat().st_size,digest(p)) for p in target_tree.rglob('*') if p.is_file()}
        if rebuilt!=current: raise ValueError('Delta does not reconstruct the published target')
    (out/DELTA_CHECKSUM).write_text(digest(out/DELTA)+'  '+DELTA+'\n',encoding='ascii');return True

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('target',type=Path);p.add_argument('--output',type=Path,default=Path('release'));a=p.parse_args();build(a.base,a.target,a.output)
