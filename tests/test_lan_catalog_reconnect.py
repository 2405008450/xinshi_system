"""可选的真实 Nginx 回环测试。XINSHI_TEST_NGINX 指向测试用 nginx 可执行文件。"""
import os
import re
import socket
import ssl
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


@pytest.mark.skipif(not os.getenv('XINSHI_TEST_NGINX'), reason='requires isolated nginx executable')
def test_catalog_connect_failures(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    binary = Path(os.environ['XINSHI_TEST_NGINX']).resolve()
    name = 'www.oa.xinshify.com.cn'
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(key, hashes.SHA256()))
    pem = tmp_path / 'ca.pem'
    private = tmp_path / 'key.pem'
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(pem, private)
    attempts, received, outcomes = [], [], []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            received.append((self.server is cloud, self.path, self.headers['X-Request-ID']))
            status = self.request.status if self.server is cloud else 200
            if status == 'disconnect':
                return
            self.send_response(status)
            self.end_headers()

    class Cloud(ThreadingHTTPServer):
        def finish_request(self, request, address):
            attempts.append(1)
            outcome = outcomes.pop(0)
            if outcome == 'stall':
                time.sleep(2)
                return
            with ctx.wrap_socket(request, server_side=True) as sock:
                sock.status = outcome
                super().finish_request(sock, address)

    deploy = Path(__file__).resolve().parents[1] / 'deploy'
    text = (deploy / 'nginx-lan.conf').read_text(encoding='utf8')
    with Cloud(('127.0.0.1', 0), Handler) as cloud, ThreadingHTTPServer(('127.0.0.1', 0), Handler) as lan:
        for server in (cloud, lan):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        inc = (deploy / 'nginx-lan-catalog.inc').read_text(encoding='utf8')
        # 保留实际分流 map、rewrite、上游连接池和错误处理，只替换监听地址、证书及测试资源。
        config = 'master_process off; daemon off;\n' + text
        config = re.sub(r'server \{\s*listen 0\.0\.0\.0:80;[^}]+}', '', config)
        config = config.replace('listen 0.0.0.0:443 ssl;', f'listen 127.0.0.1:{port};')
        config = config.replace('43.132.156.72:443', f'127.0.0.1:{cloud.server_port}')
        config = config.replace('include E:/xinshi_runtime/nginx-1.30.4/conf/mime.types;', '')
        config = config.replace('include E:/xinshi_system/deploy/nginx-lan-catalog.inc;', 'include catalog.inc;')
        config = re.sub(r'ssl_certificate_key E:/[^;]+;', 'ssl_certificate_key key.pem;', config)
        config = re.sub(r'ssl_certificate E:/[^;]+;', 'ssl_certificate ca.pem;', config)
        trust = 'proxy_ssl_trusted_certificate ca.pem;'
        config = re.sub('proxy_ssl_trusted_certificate .*?;', trust, config)
        (tmp_path / 'catalog.inc').write_text(re.sub('proxy_ssl_trusted_certificate .*?;', trust, inc), encoding='utf8')
        config = config.replace('127.0.0.1:8000', f'127.0.0.1:{lan.server_port}')
        assert '0.0.0.0:' not in config and '43.132.156.72' not in config
        (tmp_path / 'logs').mkdir()
        (tmp_path / 'temp').mkdir()
        (tmp_path / 'test.conf').write_text(config, encoding='utf8')
        proc = subprocess.Popen([str(binary), '-p', './', '-c', 'test.conf'], cwd=tmp_path,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    pytest.fail((tmp_path / 'logs/error.log').read_text(errors='replace'))
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.1):
                        break
                except OSError:
                    time.sleep(.03)
            for sequence, status, route in [
                ([200], 200, 'cloud'), (['stall', 200], 200, 'cloud'),
                (['stall', 'stall'], 200, 'lan-fallback'),
                (['disconnect'], 200, 'lan-fallback'),
                ([429], 429, 'cloud'), ([502], 502, 'cloud'), ([504], 504, 'cloud'),
                (['stall', 503], 503, 'cloud'),
            ]:
                attempts.clear()
                received.clear()
                outcomes[:] = sequence
                conn = HTTPConnection('127.0.0.1', port, timeout=7)
                conn.request('GET', '/api/chat/sessions?mine=1&test=2')
                response = conn.getresponse()
                response.read()
                conn.close()
                assert (response.status, response.getheader('X-Xinshi-Api-Route')) == (status, route), sequence
                assert len(attempts) == len(sequence) and not outcomes
                assert len({item[2] for item in received}) == 1
                assert received[-1][:2] == (route == 'cloud',
                    ('/api' if route == 'cloud' else '') + '/chat/sessions?mine=1&test=2')
            from tools.chat_transfer import parse_transfer
            lines = (tmp_path / 'logs/xinshi-lan-access.log').read_text().splitlines()
            records = [r for line in lines if (r := parse_transfer(line))]
            assert len(records) == 8
            assert records[0]['upstream_bytes'] == 0 and records[0]['body_ms'] is not None
            assert records[1]['attempts'] == 2 and not records[1]['fallback']
            assert records[2]['attempts'] == 3 and records[2]['fallback']
            assert all('mine=' not in line for line in lines)
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            cloud.shutdown()
            lan.shutdown()
