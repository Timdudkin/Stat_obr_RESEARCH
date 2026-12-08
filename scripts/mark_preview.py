"""Mark a checked-out branch snapshot before packaging; never change repository source."""
import hashlib,sys,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from update_manager import BRANCH,config,write_json
root=Path(__file__).resolve().parents[1]
branch,sha=sys.argv[1:3]
if not BRANCH.fullmatch(branch) or not re.fullmatch('[0-9a-f]{40}',sha):raise SystemExit('Invalid preview branch or commit')
tag='preview-'+hashlib.sha256(branch.encode()).hexdigest()[:12]+'-'+sha
write_json(root/'version.json',{**config(root),'branch':branch,'release_tag':tag,'preview':True});print(tag)
