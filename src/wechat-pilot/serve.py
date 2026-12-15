"""Serve the offline viewer and a pristine download. Never expose repository paths."""
import argparse
import json
import runpy
import time
import os
import errno
import hashlib
import socket
import sys
import webbrowser
import shutil
import subprocess
import threading
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

APP = Path(__file__).with_name("Secretary.html")
DOWNLOAD = "Secretary-v0.385.html"

PACKAGE = "Secretary-v0.385.zip"
FILES = ("Secretary.html", "Check-Tables.html", "Verify-Local.cmd", "tools/verify-tables.cjs", "test_sheet_rooms.py", "test_sheet_people.py", "test_sheet_batch.py", "test_sheet_origin.py", "test_sheet_circle.py", "test_sheet_month.py", "test_sheet_ideas.py", "test_sheet_recap.py", "test_sheet_waiting.py", "test_sheet_pledges.py", "test_pocket_trial.py", "test_sheet_cash.py", "test_sheet_topics.py", "test_sheet_identity.py", "test_sheet_track.py", "test_sheet_panel.py", "test_csv_routes.py", "CSV.cmd", "tools/local_tables.py", "test_local_tables.py", "test_wx_periods.py", "Monthly.cmd", "tools/monthly.py", "test_life_review.py", "README.md", "serve.py", "test_pilot.py", "test_followup.py", "test_work.py", "test_tools.py", "test_group.py", "test_group_order.py", "test_meeting.py", "test_hours.py", "test_goals.py", "test_budget.py", "test_panel.py", "test_round.py", "test_deals.py", "test_deal_changes.py", "test_deal_check.py", "test_deal_brief.py", "test_pause.py", "test_auto_pause.py", "test_calendar.py", "test_zones.py", "test_series.py", "test_calendar_month.py", "test_calendar_year.py", "test_reschedule.py", "test_calendar_save.py", "test_cycles.py", "test_care.py", "test_links.py", "test_ledger.py", "test_gaps.py", "test_statement.py", "test_device.py", "test_devices.py", "test_roundtrip.py", "test_terms.py", "test_contract_delivery.py", "test_contract_tasks.py", "test_export.py", "test_travel.py", "test_search.py", "test_prices.py", "test_order_revision.py", "test_quote_sent.py", "test_deal_round.py", "test_quote_expiry.py", "test_expiry_link.py", "test_inbox.py", "test_ocr.py", "test_rhythm.py", "test_reviews.py", "test_fold.py", "test_delivery.py", "test_suppliers.py", "test_shopping.py", "test_library.py", "test_attachments.py", "test_word.py", "test_pdf.py", "test_voice.py", "test_voice_alias.py", "test_sequence.py", "test_readback.py", "test_iphone.py", "test_wechat_capture.py", "test_wechat_drop.py", "test_wechat_blocks.py", "test_wechat_fresh.py", "test_wechat_quick.py", "test_avatars.py", "test_crop.py", "test_memory_task_drafts.py", "test_memory_followup.py", "test_pc_retry.py", "test_memory_remaining.py", "test_memory_totals.py", "test_portable_text.py", "test_probe_recovery.py", "test_probe_route.py", "test_memory_mark_route.py", "test_memory_guard.py", "test_memory_progress.py", "test_memory_manual.py", "test_memory_trail_filter.py", "test_memory_trail.py", "test_memory_promises.py", "test_memory_diagnostics.py", "test_memory_batch_numbers.py", "test_local_delivery.py", "tools/local_delivery.py", "test_memory_yearly.py", "test_memory_wx_faces.py", "test_memory_focus.py", "test_memory_mask.py", "test_memory_db_compare.py", "test_memory_db_view.py", "test_memory_db_counts.py", "test_memory_schema.py", "test_memory_receipt.py", "test_local_audit.py", "WX1-Check.html", "tools/build_audit.py", "test_memory_counts.py", "test_memory_wx_wishes.py", "test_memory_help_batches.py", "test_memory_neighbors.py", "test_memory_pages.py", "test_memory_multibatch.py", "test_memory_wx1.py", "test_memory_contract.py", "test_memory_help.py", "test_memory_rejected.py", "test_memory_judgment.py", "test_memory_accounts.py", "test_memory_meeting.py", "test_memory_saved.py", "test_memory_combine.py", "test_memory_discovery.py", "test_memory_wishes.py", "test_memory_pending.py", "test_memory_marks.py", "test_memory_context.py", "test_memory_people.py", "test_memory_table.py", "test_memory_topic.py", "test_memory_years.py", "test_memory.py", "test_reply_transfer.py", "test_reply_skip.py", "test_coverage.py", "test_reply_priority.py", "test_local_resume.py", "test_local_receipt.py", "test_device_add.py", "test_shared_preview.py", "test_shared_faces.py", "test_backup_disks.py", "test_backup_folders.py", "test_brief_slots.py", "test_brief_file.py", "test_table_months.py", "test_table_reuse.py", "test_table_gaps.py", "test_table_audit.py", "test_calendar_travel.py", "test_calendar_export.py", "test_english_promises.py", "test_english_leads.py", "test_holds_english.py", "test_classify_roles.py", "test_reply_variant.py", "test_reply_partial.py", "test_brief_audio.py", "test_phone_brief.py", "test_wechat_relative.py", "test_wechat_day.py", "test_table_pending.py", "test_table_resume.py", "test_table_hold.py", "test_device_history.py", "test_device_summary.py", "test_work_text.py", "test_welcome.py", "test_pocket_compare.py", "test_pocket_group_faces.py", "test_table_topic.py", "test_table_people.py", "test_window_replies.py", "test_table_window.py", "test_scan_review.py", "test_album_queue.py", "test_scoped_album.py", "test_missing_faces.py", "test_review_sources.py", "test_combined_reply.py", "test_reply_people.py", "test_recent_faces.py", "test_probe_copy.py", "test_cipher_copy.py", "test_receive_drop.py", "test_brief_layout.py", "test_restore_party.py", "test_work_origin.py", "test_receipt_follow.py", "test_capture_follow.py", "test_capture_photo.py", "test_photo_jump.py", "test_album.py", "test_face_zoom.py", "test_pocket_undo.py", "test_pocket_next.py", "test_pocket_alias.py", "test_pocket_scope.py", "test_project_focus.py", "test_person_work.py", "test_person_lookup.py", "test_single_face.py", "test_message_face.py", "test_precise_transfer.py", "test_seconds.py", "test_message_clock.py", "test_speaker.py", "test_pocket_merge.py", "test_reader.py", "test_day_faces.py", "test_pocket_faces.py", "test_photo_remap.py", "test_history_split.py", "test_alias_split.py", "test_recipient.py", "test_receive.py", "test_photo_paste.py", "test_vcard.py", "test_photo_assign.py", "test_gallery.py", "test_identity.py", "test_photo_pack.py", "test_wechat_split.py", "test_pocket.py", "test_pocket_reply.py", "test_pocket_share.py", "test_wechat_receive.py", "test_wechat_transfer.py", "test_wechat_share.py", "test_wechat_multi.py", "test_wechat_progress.py", "WeChat.cmd", "Receive.cmd", "test_merge.py", "test_cases.py", "test_clauses.py", "test_flows.py", "test_shift.py", "test_service.py", "test_payment.py", "test_context.py", "test_corrections.py", "test_style.py", "test_revisit.py", "test_callback.py", "test_callback_read.py", "test_callback_brief.py", "test_cadence.py", "test_holds.py", "test_team.py", "test_team_undo.py", "test_launch.py", "Start.cmd", "Welcome.cmd", "Check-PC.cmd", "test_pc_health.py", "test_pc_refresh.py", "test_monthly.py", "test_delay.py", "test_history.py", "test_project_archive.py", "test_archive_letters.py", "test_archive_brief.py", "test_archive_read.py", "test_archive_anchor.py", "test_waiting.py", "test_promises.py", "test_digest.py", "test_facts.py", "test_versions.py", "test_register.py", "test_needs.py", "test_mail_review.py", "test_mail_slot.py", "test_need_lines.py", "test_exchanges.py", "test_classify.py", "test_leads.py", "test_lead_brief.py", "test_lead_alert.py", "test_intake.py", "test_intake_file.py", "test_table_intake.py", "test_table_issues.py", "test_table_identity.py", "test_batch_review.py", "test_batch_progress.py", "test_batch_archive.py", "test_batch_bundle.py", "test_batch_merge.py", "test_batch_brief.py", "test_match.py", "test_supply.py", "docs/Coverage.md",
         "docs/Product.md", "docs/03-memory.md", "tools/check_memory.py", "tools/memory_schema.py", "docs/Windows.md", "docs/WX-LOCAL-001.md", "Check-Backup.cmd", "tools/check_backup.py", "tools/Inspect-Local.ps1")

WELCOME = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>微信秘书 · 本机启动</title>
<style>
*{box-sizing:border-box}body{background:#f4f5f9;color:#19191d;margin:0;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif;display:grid;min-height:100vh;place-items:center;padding:18px}
main{background:white;border-radius:26px;padding:clamp(20px,5vw,36px);width:min(100%,440px);box-shadow:0 8px 38px #1427510a}
small,p{color:#5b5b67}h1{font-size:26px;margin:8px 0 0;letter-spacing:-.6px}
a{display:block;border-radius:14px;background:#f0f5ff;color:#005bc5;text-align:center;text-decoration:none;font-weight:600;padding:12px;margin:10px 0}
a:first-of-type{background:#0068d8;color:white}a:focus-visible{outline:3px solid #e17c00;outline-offset:2px}
</style><main><small>Jason　/　本机启动</small><h1>准备好再打开简报</h1>
<p>此页未加载联系人或任务。请确认屏幕周围的环境适合查看工作资料。</p>
<a href="/#jason/brief">打开简报</a><a href="/#jason/receive">接收手机回执</a>
<a href="/#jason/scan">核对微信扫描结果</a>
<small>此页只用于避免登录时自动显示工作内容，不提供身份验证。关闭浏览器后，本机服务仍会运行。可在启动窗口按 Ctrl+C 停止。</small></main></html>""".encode("utf-8")


def mobile_content(app, worker):
    # Only the opt-in reader permits the dedicated same-origin worker.
    shell = app.replace(b'<html ', b'<html data-reader="yes" ', 1).replace(
        b"default-src 'none';", b"default-src 'none'; worker-src 'self';", 1)
    if not worker:
        return shell
    digest = hashlib.sha256(shell).hexdigest()
    script = r"""
const expected = 'DIGEST';
const reader = new URL('/mobile/', self.location.origin).href;
const store = 'jason-pocket-reader-v1';
async function valid(response){
 if(!response || response.status!==200)return false;
 const hash=await crypto.subtle.digest('SHA-256',await response.clone().arrayBuffer());
 return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('')===expected;
}
async function saveShell(){
 const response=await fetch(reader,{cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
 if(!await valid(response))throw Error('Reader integrity');
 const copy=new Response(await response.arrayBuffer(),{headers:{
  'Content-Type':'text/html; charset=utf-8','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'
 }});
 await (await caches.open(store)).put(reader,copy);
}
self.addEventListener('install',event=>event.waitUntil((async()=>{
 await saveShell();
 await self.skipWaiting();
})()));
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('fetch',event=>{
 const r=event.request;
 if(r.method!=='GET'||r.mode!=='navigate'||r.url!==reader)return;
 event.respondWith((async()=>{
  try{return await fetch(r)}
  catch{
   const cached=await (await caches.open(store)).match(reader);
   if(!await valid(cached))return Response.error();
   // The navigation marker belongs to this response only. The stored shell stays byte-identical.
   const html=(await cached.text()).replace('<html data-reader="yes" ','<html data-reader="yes" data-offline-copy="yes" ');
   return new Response(html,{headers:{
    'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
    'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'
   }});
  }
 })());
});
self.addEventListener('message',event=>{
 if(!['check','repair'].includes(event.data)||!event.ports.length)return;
 event.waitUntil((async()=>{
  if(event.data==='repair'){
   try{await saveShell()}catch{event.ports[0].postMessage(null);return}
  }
  const cached=await (await caches.open(store)).match(reader);
  event.ports[0].postMessage(await valid(cached)?{digest:expected,version:'APP_VERSION'}:null);
 })());
});
"""
    return script.replace('DIGEST', digest).replace('APP_VERSION', DOWNLOAD.split('-v', 1)[1].split('.html', 1)[0]).encode('utf-8')


def package():
    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
        for name in FILES:
            source = APP.parent / name
            if source.is_symlink() or APP.parent.resolve() not in source.resolve().parents:
                raise ValueError("Invalid bundle path")
            archive.write(source, name)
    return buf.getvalue()


def configure_pdf(server):
    if server.server_address[0] != "127.0.0.1":
        raise ValueError("Loopback only")
    server.pdf = shutil.which("pdftotext")
    server.pdf_slot = threading.Lock()


def pdf_text(engine, raw):
    # Read through pipes only, with an output ceiling independent of input size.
    command = [engine, "-layout", "-enc", "UTF-8", "-eol", "unix", "-l", "101", "-", "-"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as child:
        def feed():
            try:
                with child.stdin:
                    child.stdin.write(raw)
            except OSError:
                pass

        writer = threading.Thread(target=feed, daemon=True)
        timer = threading.Timer(15, child.kill)
        timer.start()
        writer.start()
        try:
            result = child.stdout.read(5000001)
            if len(result) > 5000000 or child.wait() or not result.endswith(b"\f"):
                raise ValueError()
            if result.count(b"\f") > 100:
                raise ValueError()
            return result
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()
            writer.join(timeout=1)


class Viewer(BaseHTTPRequestHandler):
    def serve_pdf(self, engine):
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 5 <= size <= 2000000:
                raise ValueError()
        except ValueError:
            self.send_error(400)
            return
        if not self.server.pdf_slot.acquire(False):
            self.send_error(429)
            return
        try:
            self.connection.settimeout(10)
            raw = self.rfile.read(size)
            if len(raw) != size or not raw.startswith(b"%PDF-"):
                raise ValueError()
            data = pdf_text(engine, raw)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (ValueError, OSError, subprocess.SubprocessError):
            self.send_error(422)
        finally:
            self.server.pdf_slot.release()

    def local_engine(self, name):
        return (self.server.server_address[0] == "127.0.0.1"
                and self.headers.get("Host") == "127.0.0.1:%d" % self.server.server_port
                and getattr(self.server, name, None))

    def refresh_snapshot(self, memory=False):
        if not self.local_engine("db_counts" if memory else "pc_snapshot"):
            self.send_error(404)
            return
        host = "127.0.0.1:%d" % self.server.server_port
        if (self.headers.get_all("Host") != [host]
                or self.headers.get_all("Origin") != ["http://" + host]
                or self.headers.get_all("X-Secretary-Check") != ["refresh"]
                or self.headers.get_all("Content-Length") != ["0"]
                or "Transfer-Encoding" in self.headers):
            self.send_error(403)
            return
        if memory:
            report = self.server.db_counts
        else:
            if not self.server.health_lock.acquire(False):
                self.send_error(409)
                return
            try:
                report = pc_snapshot()
                self.server.pc_snapshot = report
            finally:
                self.server.health_lock.release()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=ascii")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(report)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(report)

    def do_POST(self):
        if self.path == "/memory-counts":
            return self.refresh_snapshot(memory=True)
        if self.path == "/pc-refresh":
            return self.refresh_snapshot()
        engine = self.local_engine("pdf" if self.path == "/pdf" else "ocr")
        if not engine or self.path not in ("/ocr", "/pdf"):
            self.send_error(404)
            return
        if (self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get("Content-Type") != "application/octet-stream"
                or "Transfer-Encoding" in self.headers):
            self.send_error(403)
            return
        if self.path == "/pdf":
            return self.serve_pdf(engine)
        try:
            width, height = (int(self.headers.get(k, "")) for k in ("X-Width", "X-Height"))
            if not (1 <= width <= 4096 and 1 <= height <= 4096
                    and width * height == int(self.headers.get("Content-Length", "")) <= 6000000):
                raise ValueError()
        except ValueError:
            self.send_error(400)
            return
        if not self.server.slot.acquire(False):
            self.send_error(429)
            return
        try:
            self.connection.settimeout(10)
            pixels = self.rfile.read(width * height)
            if len(pixels) != width * height:
                self.send_error(400)
                return
            raster = ("P5\n%d %d\n255\n" % (width, height)).encode() + pixels
            result = subprocess.run([engine, "stdin", "stdout", "-l", self.server.languages, "--psm", "6"],
                                    input=raster, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    timeout=20, check=True)
            data = result.stdout
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (subprocess.SubprocessError, OSError):
            self.send_error(503)
        finally:
            self.server.slot.release()

    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, include_body):
        if self.server.server_address[0] == "127.0.0.1" and self.headers.get_all("Host") != ["127.0.0.1:%d" % self.server.server_port]:
            self.send_error(403)
            return
        route = urlsplit(self.path).path
        welcome = route == "/welcome" and self.server.server_address[0] == "127.0.0.1" and getattr(self.server, "welcome", False)
        if not welcome and route not in ("/", "/mobile/", "/mobile/reader.js", "/Secretary.html", "/" + DOWNLOAD, "/" + PACKAGE):
            self.send_error(404)
            return
        bundle = route == "/" + PACKAGE
        content = WELCOME if welcome else package() if bundle else (getattr(self.server, "app_bytes", None) or APP.read_bytes())
        worker = route == "/mobile/reader.js"
        if worker or route == "/mobile/":
            content = mobile_content(content, worker)
        if route == "/" and self.local_engine("db_counts"):
            content = content.replace(b"<html ", b'<html data-db-counts="enabled" ', 1)
        if route == "/" and self.local_engine("pc_snapshot"):
            content = content.replace(b"<html ", b'<html data-health="' + self.server.pc_snapshot + b'" ', 1)
        if route in ("/", "/Secretary.html") and (self.local_engine("ocr") or self.local_engine("pdf")
                or (route == "/" and (self.local_engine("pc_snapshot") or self.local_engine("db_counts")))):
            content = content.replace(b"default-src 'none';", b"default-src 'none'; connect-src 'self';", 1)
            if self.local_engine("pdf"):
                content = content.replace(b"<html ", b'<html data-pdf="enabled" ', 1)
            if self.local_engine("ocr"):
                content = content.replace(b"<html ", b'<html data-ocr="' + self.server.languages.encode() + b'" ', 1)
        self.send_response(200)
        self.send_header("Content-Type", "application/zip" if bundle else "text/javascript; charset=utf-8" if worker else "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        if welcome:
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if bundle:
            self.send_header("Content-Disposition", f'attachment; filename="{PACKAGE}"')
        elif route == "/" + DOWNLOAD:
            self.send_header("Content-Disposition", f'attachment; filename="{DOWNLOAD}"')
        self.end_headers()
        if include_body:
            self.wfile.write(content)

    def log_message(self, *args):
        pass

def configure_ocr(server):
    if server.server_address[0] != "127.0.0.1":
        raise ValueError("Loopback only")
    engine = shutil.which("tesseract")
    if not engine:
        return
    try:
        langs = subprocess.run([engine, "--list-langs"], capture_output=True,
                               timeout=5, check=True).stdout.decode(errors="replace").splitlines()
    except (OSError, subprocess.SubprocessError):
        return
    server.languages = "+".join(x for x in ("chi_sim", "chi_tra", "eng") if x in langs)
    if server.languages:
        server.slot = threading.Lock()
        server.ocr = engine

class LocalServer(ThreadingHTTPServer):
    health_lock = threading.Lock()
    # Windows permits overlapping binds with SO_REUSEADDR. Use one owner.
    allow_reuse_address = sys.platform != "win32"
    allow_reuse_port = False

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def checked_app():
    if APP.is_symlink():
        raise ValueError("link")
    data = APP.read_bytes()
    stamp = APP.parent / "tools" / "Inspect-Local.ps1"
    if stamp.is_symlink() or stamp.parent.is_symlink():
        raise ValueError("link")
    digest = hashlib.sha256(data).hexdigest()
    if digest not in stamp.read_text(encoding="utf-8-sig") or DOWNLOAD.encode() not in data:
        raise ValueError("version mismatch")
    return data


def launch_browser(url):
    try:
        opened = webbrowser.open_new_tab(url)
    except (OSError, webbrowser.Error):
        opened = False
    if not opened:
        print("浏览器未自动打开，请手动访问上方地址。", flush=True)


def free_band(path):
    if not path:
        return -1
    try:
        free = shutil.disk_usage(path).free
    except OSError:
        return -1
    return 0 if free < 5 * 2**30 else 1 if free < 20 * 2**30 else 2


def local_listener(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return 1
    except ConnectionRefusedError:
        return 0
    except OSError:
        return -1


def pc_snapshot():
    system = os.environ.get("SystemRoot") if sys.platform == "win32" else "/"
    status = [int(time.time()), free_band(system), free_band(APP.parent),
              local_listener(11434), local_listener(18789)]
    return ",".join(map(str, status)).encode("ascii")


def memory_counts(path):
    checker = runpy.run_path(str(APP.parent / 'tools' / 'memory_schema.py'))
    report = checker['inspect_snapshot'](path, counts=True)
    return json.dumps(report, allow_nan=False).encode('ascii')


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--cloud-preview", action="store_true")
    parser.add_argument("--memory-counts", type=Path)
    parser.add_argument("--check-pc", action="store_true")
    parser.add_argument("--wechat", action="store_true")
    parser.add_argument("--welcome", action="store_true")
    parser.add_argument("--receive", action="store_true")
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--pdf", action="store_true")
    args = parser.parse_args(argv)
    if args.memory_counts and (args.cloud_preview or args.welcome or args.check_pc or args.receive or args.wechat):
        parser.error("Memory counts require a separate local launch")
    if args.welcome and (not args.open_browser or args.wechat or args.receive or args.check_pc or args.ocr or args.pdf):
        parser.error("Welcome requires a separate local browser launch")
    if args.receive and (not args.open_browser or args.wechat or args.check_pc):
        parser.error("Receive requires a separate local browser launch")
    if args.check_pc and (not args.open_browser or args.wechat):
        parser.error("PC check requires a separate local browser launch")
    if args.wechat and not args.open_browser:
        parser.error("WeChat entry requires local browser launch")
    cloud = args.cloud_preview
    if cloud and (args.ocr or args.pdf or args.open_browser):
        parser.error("Browser launch, OCR and PDF are local only")
    addr = ("0.0.0.0", 3000) if cloud else ("127.0.0.1", 8765)
    verified = None
    if args.open_browser or args.memory_counts:
        try:
            verified = checked_app()
        except (OSError, ValueError):
            print("页面或校验文件缺失、版本不符或已改动。请将完整试用包解压至新的空目录。")
            return 3
    try:
        server = (ThreadingHTTPServer if cloud else LocalServer)(addr, Viewer)
    except OSError as exc:
        if cloud:
            raise
        if exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) == 10048:
            print("8765 端口已占用。请检查已启动的秘书窗口，未打开占用端口的页面。")
        else:
            print("无法监听本机 8765 端口，可能已占用或受系统限制。未修改设置。")
        return 4
    with server:
        if args.memory_counts:
            try:
                server.db_counts = memory_counts(args.memory_counts)
            except Exception:
                print("数据库核对未启动。请使用已关闭的第一版 memory.sqlite 工作快照，并检查 Python 和 SQLite 版本。")
                return 5
        if verified is not None:
            server.app_bytes = verified
            server.welcome = args.welcome
            if args.check_pc:
                server.pc_snapshot = pc_snapshot()
        if args.ocr:
            configure_ocr(server)
        if args.pdf:
            configure_pdf(server)
            if not server.pdf:
                print("PDF unavailable: pdftotext missing")
        if not cloud:
            url = "http://127.0.0.1:8765/" + ("welcome" if args.welcome else "#jason/receive" if args.receive else "#jason/wechat" if args.wechat else "#jason/health" if args.check_pc else "#connect" if args.open_browser and not (args.memory_counts or args.ocr or args.pdf) else "")
            print("微信秘书已启动", url, "请保留此窗口，先保存工作再按 Ctrl+C 停止。", flush=True)
            if args.open_browser:
                threading.Thread(target=launch_browser, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("服务已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
