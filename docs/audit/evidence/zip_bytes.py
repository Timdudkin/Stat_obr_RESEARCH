"""Build two immutable Git archives with one different filesystem timestamp."""
import hashlib,io,json,os,subprocess,sys,tarfile,tempfile,zipfile
from pathlib import Path
sha='84e0acbbabd8d445773932f44550e1105d9f0b1c'
tar=subprocess.check_output(['git','archive',sha]); res=[]; manifests=[]
with tempfile.TemporaryDirectory() as root:
    for i in (0,1):
        tree=Path(root)/str(i);tree.mkdir()
        with tarfile.open(fileobj=io.BytesIO(tar)) as tf:tf.extractall(tree,filter='data')
        stamp=1700000000+60*i;os.utime(tree/'version.json',(stamp,stamp))
        subprocess.run([sys.executable,'scripts/package_release.py'],cwd=tree,check=True,stdout=subprocess.DEVNULL)
        z=next((tree/'release').glob('*.zip'));res.append(hashlib.sha256(z.read_bytes()).hexdigest())
        with zipfile.ZipFile(z) as a:manifests.append({n:hashlib.sha256(a.read(n)).hexdigest() for n in a.namelist()})
print(json.dumps({'sha256':res,'same_members_and_content':manifests[0]==manifests[1],'members':len(manifests[0])}))
