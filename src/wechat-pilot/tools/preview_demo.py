"""Standalone personal preview. Run only on an authenticated Cloud HTTP preview.
The shipped local viewer, download and dedicated offline reader are unchanged.
"""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
import runpy
from urllib.parse import urlsplit

DIR = Path(__file__).resolve().parent
server = runpy.run_path(str(DIR.parent / 'serve.py'))


def build():
    html = server['APP'].read_text(encoding='utf-8')
    script = (DIR / 'demo_entry.js').read_text(encoding='utf-8')
    # Apply a preview-only entry. Abort on source changes. This route never
    # accepts external tables. The desktop / local-only picker is not used.
    def edit(before, after):
        nonlocal html
        if html.count(before) != 1:
            raise RuntimeError('预览代码与主程序版本不一致')
        html = html.replace(before, after)

    edit('function showEntry(){',
         script + '\nfunction showEntry(){\n if(deskEntry&&entryReady&&!paused&&!sheetDesk)return showPreview();')
    edit('if(desk&&(!deskLocal()||!desk.session||desk.session!==sheetDesk||paused))return;',
         'if(desk&&(!fromPreview(desk.session)||chooseOriginal||paused))return;')
    edit('if(!local&&!example){', 'if(!local&&!example&&!fromPreview(linkedDesk)){')
    edit('if(pocketOnly){\n $(\'#readerHome\').hidden=false;',
         """if(location.pathname==='/demo/'||!location.hash||location.hash==='#connect'){
 deskEntry=true;entryReady=true;
 $('main').classList.add('startHere');
 showPreview(location.hash!=='#connect');
}else if(pocketOnly){
 $('#readerHome').hidden=false;""")
    return html.encode('utf-8')


class Preview(server['Viewer']):
    def serve(self, include_body):
        if urlsplit(self.path).path not in ('/', '/demo/'):
            return super().serve(include_body)
        content = self.server.demo
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if include_body:
            self.wfile.write(content)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cloud-preview', action='store_true')
    args = parser.parse_args()
    address = ('0.0.0.0', 3000) if args.cloud_preview else ('127.0.0.1', 0)
    with ThreadingHTTPServer(address, Preview) as app:
        app.demo = build()
        print(app.server_port, flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
