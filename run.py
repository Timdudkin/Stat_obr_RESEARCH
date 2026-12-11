"""Local launcher; the supervisor stays outside versioned application slots."""
import argparse
from contextlib import nullcontext
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'backend'))

def main():
    from update_manager import configure_console
    configure_console()
    parser=argparse.ArgumentParser(description='Stat_obr Research Lab — local server')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--data-dir',default=None)
    parser.add_argument('--serve-only',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.port!=8765: raise SystemExit('Поддерживается только порт 8765.')
    data=Path(args.data_dir or os.environ.get('STOBR_DATA_DIR',str(ROOT/'projects'))).resolve()
    if not args.serve_only:
        from update_manager import supervise
        return supervise(ROOT,data)
    from update_manager import ensure_slot_guard, assert_workspace_compatible, prepare_workspace, exclusive, WORKSPACE_GUARD
    ensure_slot_guard(ROOT)
    supervised=os.environ.get('STOBR_WORKSPACE_GUARD')==str(WORKSPACE_GUARD)
    with (nullcontext() if supervised else exclusive(ROOT)):
        assert_workspace_compatible(ROOT,data)
        if not supervised:
            prepare_workspace(ROOT,ROOT,data)
        os.environ['STOBR_DATA_DIR']=str(data)
        import uvicorn
        from api.server import app
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=args.port))
        app.state.request_shutdown=lambda: setattr(server,'should_exit',True)
        print('Stat_obr Research Lab: http://127.0.0.1:8765')
        print('Папка исследований:',data)
        server.run()
        if not server.started: raise SystemExit(1)

if __name__=='__main__':main()
