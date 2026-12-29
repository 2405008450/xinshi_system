"""Read LAN access logs or a pipe and emit chat transfer timings as JSON lines."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import re
import sys


_REQUEST = re.compile(
    r'\[([^\]]+)\] "GET /(?:api/)?chat/sessions(?:/updates)?/? HTTP/[^"]+" '
    r'(\d+) (\d+) request_id=(\S+) upstream=(.*?) request_time=([\d.]+) '
    r'upstream_connect=(.*?) upstream_header=(.*?) upstream_response=(.*?) server_timing=')
_ATTEMPT = re.compile(r'\s+(?:,|:)\s+|,\s*')


def parse_transfer(line):
    match = _REQUEST.search(line)
    if not match:
        return None
    at, status, sent, request_id, upstream, total, connect, header, response = match.groups()
    at = datetime.fromisoformat(at)
    if at.tzinfo is None:
        return None
    fields = dict(re.findall(r'(upstream_bytes|upstream_encoding|sent_encoding|api_route)="([^"]*)"', line))
    attempts = _ATTEMPT.split(upstream)

    def last_ms(value):
        last = _ATTEMPT.split(value)[-1]
        return round(float(last) * 1000) if last != '-' else None

    head, end = last_ms(header), last_ms(response)
    size = _ATTEMPT.split(fields.get('upstream_bytes', '-'))[-1]
    return dict(at=at.astimezone(timezone(timedelta(hours=8))).isoformat(), request_id=request_id,
                route='updates' if '/sessions/updates' in line else 'sessions',
                status=int(status), attempts=len(attempts), api_route=fields.get('api_route'),
                fallback=fields.get('api_route') == 'lan-fallback' or
                (len(attempts) > 1 and attempts[-1] == '127.0.0.1:8000'), total_ms=last_ms(total),
                connect_ms=last_ms(connect), header_ms=head, response_ms=end,
                body_ms=end - head if head is not None and end is not None and end >= head else None,
                upstream_bytes=int(size) if size.isdigit() else None, sent_bytes=int(sent),
                upstream_encoding=fields.get('upstream_encoding'), sent_encoding=fields.get('sent_encoding'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', nargs='?', type=argparse.FileType('r', encoding='utf8', errors='replace'),
                        default=sys.stdin)
    parser.add_argument('--min-body-ms', type=int, default=0)
    args = parser.parse_args()
    for line in args.log:
        row = parse_transfer(line)
        if row and (row['body_ms'] or 0) >= args.min_body_ms:
            print(json.dumps(row), flush=True)
