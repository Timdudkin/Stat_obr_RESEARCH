"""Build deterministic allowlisted application package and SHA-256 sidecar."""
import argparse
from pathlib import Path
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from update_manager import ARCHIVE,CHECKSUM,allowed_path,digest,config

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='release');p.add_argument('--tag');a=p.parse_args()
    if a.tag and a.tag!=config(ROOT).get('release_tag','v'+config(ROOT)['version']): raise SystemExit('Tag does not match version.json')
    out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out/ARCHIVE,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in sorted(ROOT.rglob('*')):
            if not path.is_file() or path.is_symlink():continue
            name=path.relative_to(ROOT).as_posix()
            if allowed_path(name):z.write(path,name)
    (out/CHECKSUM).write_text(digest(out/ARCHIVE)+'  '+ARCHIVE+'\n',encoding='ascii')
    print(out/ARCHIVE)
if __name__=='__main__':main()
