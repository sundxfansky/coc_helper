"""COCHelper loopback-only installer. Runs with the system Python, before pip is available."""

import argparse
import datetime
from collections import deque
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import socket
import subprocess
import threading
import time
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

import bundle
from bundle import ROOT, NAME, PORTABLE, BUILT, BINARIES, require
from portable_runtime import verify_build

PYTHON = ROOT / '.tools/mac-python/bin/python'
NDK = Path.home() / 'Library/Android/sdk/ndk/28.2.13676358'
LOGS = ROOT / '.tools/deploy/logs'
WEB = Path(__file__).parent
VIEWER = 'http://127.0.0.1:8795'
PLANS = {
    'deploy': ['system', 'resources', 'verify', 'python', 'docker', 'launch', 'viewer'],
    'export': ['system', 'verify', 'bridge', 'pack'],
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    with build_opener(ProxyHandler({}), NoRedirect()).open(VIEWER + url, timeout=3) as res:
        return res.read()


def occupied():
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(('127.0.0.1', 8795)) == 0


def viewer_ready():
    # A matching build from another checkout cannot validate this deployment.
    pid = subprocess.check_output(['/usr/sbin/lsof', '-nP', '-iTCP:8795', '-sTCP:LISTEN', '-t'],
                                  text=True, timeout=5).strip()
    require(pid.isdigit(), 'Unexpected listener on 8795')
    cwd = subprocess.check_output(['/usr/sbin/lsof', '-a', '-p', pid, '-d', 'cwd', '-Fn'], text=True, timeout=5)
    require('n' + str(ROOT) in cwd.splitlines(), '8795: different checkout')
    info = json.loads(fetch('/health'))
    require(info.get('build') == 190032022 and info.get('engine') == 'libg' and info.get('live') is True,
            '8795: incompatible native server')
    require(b'<html data-native-build="190032022" data-layout-links lang="zh-CN"' in fetch('/?lang=zh-CN')
            and b'<html data-replay-stage lang="zh-CN"' in fetch('/replay-stage?lang=zh-CN'), 'Outdated viewer')
    controls = fetch('/hero-cards.js')
    require(b'export function portraitAction(' in controls
            and b'export function showEquipment(' in controls, 'Outdated viewer')
    return info


def ready_python(executable, check_modules=False):
    if not executable or not os.access(executable, os.X_OK):
        return False
    code = 'import sys;sys.exit(1) if sys.version_info < (3,11) else None'
    if check_modules:
        code += ';import jsonschema'
    return subprocess.run([executable, '-IB', '-c', code], capture_output=True, timeout=20).returncode == 0


class Deployment:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.status = 'idle'
        self.step = -1
        self.mode = 'deploy'
        self.lines = deque(maxlen=300)
        self.fraction = 0
        self.path = None
        self.started = self.elapsed = 0

    def snapshot(self):
        with self.lock:
            elapsed = time.monotonic() - self.started if self.status == 'running' else self.elapsed
            return dict(mode=self.mode, status=self.status, step=self.step, fraction=self.fraction,
                        elapsed=int(elapsed), log=list(self.lines), name=NAME,
                        file=str(self.path or ''), root=str(ROOT), plans=PLANS,
                        bundle=(ROOT / NAME).is_file(), installed=all((ROOT / p).exists() for p in bundle.PARTS[:3]))

    def log(self, text):
        stamp = datetime.datetime.now().strftime('%H:%M:%S')
        line = f'{stamp}  {text}'
        with self.lock:
            self.lines.append(line)
            with self.path.open('a', encoding='utf-8') as file:
                print(line, file=file)

    def progress(self, fraction):
        if fraction - self.fraction > .005:
            with self.lock:
                self.fraction = min(.99, fraction)

    def start(self, mode):
        with self.lock:
            if self.status == 'running':
                return False
            self.status = 'running'
            self.mode, self.step, self.fraction = mode, 0, 0
            self.lines.clear()
            self.started = time.monotonic()
            self.path = LOGS / f'{datetime.datetime.now():%Y%m%d-%H%M%S-%f}-{mode}.log'
            threading.Thread(target=self.run, daemon=True).start()
            return True

    def run(self):
        status = 'failed'
        try:
            for i, name in enumerate(PLANS[self.mode]):
                with self.lock:
                    self.step, self.fraction = i, 0
                self.log(f'[{i+1}/{len(PLANS[self.mode])}] {name}')
                getattr(self, name)()
            self.log('✓ OK')
            status = 'done'
        except Exception as exc:
            self.log(f'ERROR · {exc}')
        finally:
            with self.lock:
                self.elapsed = time.monotonic() - self.started
                self.status = status

    def command(self, *args):
        self.log('› ' + ' '.join(map(str, args)))
        with subprocess.Popen(args, cwd=ROOT, umask=0o022, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, text=True, errors='replace') as child:
            for line in child.stdout:
                self.log(line.rstrip())
            require(child.wait() == 0, f'{args[0]}: exit {child.returncode}')

    def system(self):
        self.log(f'{platform.system()} {platform.machine()} · {ROOT}')
        require(platform.system() == 'Darwin' and platform.machine() == 'arm64', 'Apple Silicon macOS required')
        if self.mode == 'export':
            require(not (ROOT / NAME).exists(), f'{NAME} already exists. Move it before exporting again.')
        if self.mode == 'deploy' and occupied():
            viewer_ready()
            self.log('8795 · matching viewer')
        self.log(f'{shutil.disk_usage(ROOT).free / 2**30:.1f} GiB free')

    def resources(self):
        missing = [p for p in bundle.PARTS[:3] if not (ROOT / p).exists()]
        if not NDK.is_dir() and not (ROOT / PORTABLE).exists():
            missing.append(PORTABLE)
        if not missing:
            self.log('✓ Local runtime')
            return
        self.log('Missing: ' + ', '.join(map(str, missing)))
        require((ROOT / NAME).is_file(), f'ZIP → {ROOT / NAME}')
        require(not occupied(), 'Stop the current viewer before importing')
        bundle.restore(ROOT, self.log, self.progress)

    def verify(self):
        bundle.validate(ROOT, self.log)
        if self.mode == 'deploy':
            if NDK.is_dir():
                require((NDK / 'toolchains/llvm/prebuilt/darwin-x86_64/bin/clang').is_file(), 'Incomplete NDK')
                self.log(f'✓ {NDK}')
            else:
                bundle.verify_portable(ROOT / PORTABLE)
                self.log('✓ Portable bridge · SHA-256')

    def bridge(self):
        folder = ROOT / PORTABLE if (ROOT / PORTABLE).is_dir() else ROOT / BUILT
        verify_build(folder)
        for name in BINARIES:
            self.log(f'{name} · SHA-256 ✓')

    def pack(self):
        bundle.export_zip(ROOT, self.log, self.progress)

    def brew(self, *packages):
        require(shutil.which('brew'), 'Homebrew required: ' + ', '.join(packages))
        self.command('brew', 'install', *packages)

    def python(self):
        if not ready_python(PYTHON):
            require(not PYTHON.parents[1].exists(), f'Existing Python environment is invalid: {PYTHON.parents[1]}')
            base = next((p for p in (ROOT / '.tools/python/bin/python3.12', shutil.which('python3.12'),
                                      shutil.which('python3')) if ready_python(p)), None)
            if not base:
                self.brew('python@3.12')
                base = 'python3.12'
            self.command(base, '-m', 'venv', PYTHON.parents[1])
        if not ready_python(PYTHON, True):
            self.command(PYTHON, '-m', 'pip', 'install', 'jsonschema==4.25.1')
        self.command(PYTHON, '-IB', '-c', 'import platform,jsonschema; print(platform.python_version(), "✓ jsonschema")')

    def docker(self):
        missing = [pkg for tool, pkg in [('docker', 'docker'), ('colima', 'colima'), ('limactl', 'lima')]
                   if not shutil.which(tool)]
        if missing:
            self.brew(*missing)
        for tool in ('docker', 'colima', 'limactl'):
            require(shutil.which(tool), f'Missing: {tool}')
            self.log(f'✓ {shutil.which(tool)}')
        for folder in ('.tools/docker-local/config', '.tools/docker-probe/bin', 'macos/builds/nathannt'):
            (ROOT / folder).mkdir(parents=True, exist_ok=True)
        if not occupied():
            self.command('/bin/zsh', '-ec', 'source macos/intl_docker.zsh; docker version --format "{{.Server.Version}}"')

    def launch(self):
        if occupied():
            viewer_ready()
            self.log('✓ Reusing 8795 · no restart')
            return
        self.log('› ./启动国际服原生战斗.command --no-open')
        runtime_log = self.path.with_suffix('.viewer.log')
        self.log(str(runtime_log))
        with runtime_log.open('wb') as output, runtime_log.open('r', errors='replace') as reader:
            self.process = subprocess.Popen([ROOT / '启动国际服原生战斗.command', '--no-open'], cwd=ROOT,
                                            stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
            for _ in range(300):
                for line in reader.readlines():
                    self.log(line.rstrip())
                require(self.process.poll() is None, f'Launcher exited: {self.process.returncode} · {runtime_log}')
                if occupied():
                    try:
                        viewer_ready()
                        return
                    except OSError:
                        pass  # socket bound before the reference battle finishes
                time.sleep(.4)
            raise TimeoutError(f'8795 · {runtime_log}')

    def viewer(self):
        info = viewer_ready()
        layouts = json.loads(fetch('/api/layouts'))
        require(layouts, 'Empty layout library')
        self.log(f"{info['engine']} · {info['version']} · {len(layouts)} layouts · zh-CN ✓")
        self.log(VIEWER)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, mime='application/json', code=200):
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') != self.server.host:
            return self.send_error(403)
        files = {'/': ('panel.html', 'text/html'), '/panel.css': ('panel.css', 'text/css'),
                 '/panel.js': ('panel.js', 'text/javascript')}
        if self.path in files:
            name, mime = files[self.path]
            return self.reply((WEB / name).read_bytes(), mime)
        if self.path == '/favicon.ico':
            return self.reply(b'', code=204)
        if self.path == '/state':
            return self.reply(json.dumps(self.server.job.snapshot()).encode())
        if self.path == '/log' and self.server.job.path and self.server.job.path.is_file():
            return self.reply(self.server.job.path.read_bytes(), 'text/plain')
        self.send_error(404)

    def do_POST(self):
        if (self.headers.get('Host') != self.server.host or self.headers.get('Origin') != 'http://' + self.server.host
                or self.headers.get('X-COCHelper') != '1'):
            return self.send_error(403)
        if self.path in ('/deploy', '/export'):
            return self.reply(b'{}', code=202 if self.server.job.start(self.path[1:]) else 409)
        if self.path == '/folder':
            subprocess.Popen(['open', ROOT])
            return self.reply(b'{}')
        self.send_error(404)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-open', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS.parent / 'panel.lock').open('a+') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            port = int(lock.read())
            print(f'http://127.0.0.1:{port}/')
            if not args.no_open:
                subprocess.run(['open', f'http://127.0.0.1:{port}/'])
            return
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            lock.seek(0)
            lock.truncate(0)
            lock.write(str(server.server_port))
            lock.flush()
            server.host = f'127.0.0.1:{server.server_port}'
            server.job = Deployment()
            url = f'http://{server.host}/'
            print(f'COCHelper · {url}  (Ctrl+C to stop)', flush=True)
            if not args.no_open:
                subprocess.run(['open', url])
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                child = server.job.process
                if child and child.poll() is None:
                    child.send_signal(signal.SIGINT)


if __name__ == '__main__':
    main()
