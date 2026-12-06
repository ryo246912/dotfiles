#!/usr/bin/env python3
"""Wait for authored PR feedback and return changes to the current AI session."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def api(path):
    pages = json.loads(run('gh', 'api', path, '--paginate', '--slurp'))
    return [item for page in pages for item in page]


def feedback(repo, number, login):
    result = {}
    for kind, path in (
        ('inline', f'pulls/{number}/comments'),
        ('review', f'pulls/{number}/reviews'),
        ('conversation', f'issues/{number}/comments'),
    ):
        for item in api(f'repos/{repo}/{path}?per_page=100'):
            body = item.get('body') or ''
            if (item.get('user', {}).get('login') == login
                    or not body.strip() or body.startswith('**以下、AIでの返信**')
                    or item.get('state') in ('PENDING', 'DISMISSED')):
                continue
            key = f'{kind}:{item["id"]}'
            result[key] = hashlib.sha256(json.dumps(
                [body, item.get('updated_at'), item.get('state')],
                ensure_ascii=False).encode()).hexdigest()
    return result


def save(path, state):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(state))
    temporary.replace(path)


def poll(repo, login, state, pending, interval, number=None):
    # Keep delivered snapshots until explicitly acknowledged by the current session.
    events = []
    now = time.time()
    pulls = api(f'repos/{repo}/pulls?state=open&per_page=100')
    for pr in pulls:
        if pr['user']['login'] != login or (number and pr['number'] != number):
            continue
        key = str(pr['number'])
        current = feedback(repo, pr['number'], login)
        previous = state.get(key, {})
        changed = [k for k, value in current.items() if previous.get(k) != value]
        if not changed:
            continue
        token = hashlib.sha256(json.dumps(
            [key, current], sort_keys=True).encode()).hexdigest()
        # Redeliver an unacknowledged snapshot only after an interval so that a
        # failed handling is retried without returning immediately on every call.
        if now - pending.get(token, {}).get('delivered', 0) < interval:
            continue
        pending[token] = {'pr': key, 'feedback': current, 'delivered': now}
        events.append({'pr': pr['number'], 'url': pr['html_url'],
                       'comments': changed, 'ack': token})
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-w', '--watch', action='store_true', help='wait silently until feedback changes')
    parser.add_argument('--interval', type=int, default=300, help='seconds (default: 300)')
    parser.add_argument('--pr', type=int, help='limit to one authored PR')
    limit = parser.add_mutually_exclusive_group()
    limit.add_argument('--hours', type=float, default=9, help='stop watching after this many hours (default: 9)')
    limit.add_argument('--until', type=float, metavar='EPOCH', help='stop watching at this time (from a previous output)')
    parser.add_argument('--max-wait', type=int, default=5400,
                        help='return within this many seconds even without feedback (default: 5400)')
    parser.add_argument('--ack', metavar='TOKEN', help='acknowledge a delivered snapshot after handling it')
    args = parser.parse_args()
    if args.interval < 30:
        parser.error('--interval must be at least 30 seconds')
    if args.max_wait < 60:
        parser.error('--max-wait must be at least 60 seconds')
    if not (math.isfinite(args.hours) and args.hours > 0):
        parser.error('--hours must be a positive number')
    if args.until is not None and not math.isfinite(args.until):
        parser.error('--until must be a finite number')
    until = args.until if args.until is not None else time.time() + args.hours * 3600
    if not math.isfinite(until):
        parser.error('--hours is too large')
    now = time.time()
    wait_until = now + min(args.max_wait, max(0, until - now))

    def emit(events):
        print(json.dumps({'until': until, 'expired': time.time() >= until,
                          'events': events}, ensure_ascii=False), flush=True)
        return 0
    repo = json.loads(run('gh', 'repo', 'view', '--json', 'nameWithOwner,url'))
    login = run('gh', 'api', 'user', '--jq', '.login')
    identity = hashlib.sha256(f'{repo["url"]}:{login}'.encode()).hexdigest()
    root = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'pr-fix'
    root.mkdir(parents=True, exist_ok=True)
    path = root / f'{identity}.json'
    pending_path = root / f'{identity}.pending.json'
    with (root / f'{identity}.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error('another watcher is already running for this repository/account')
        state = json.loads(path.read_text()) if path.exists() else {}
        pending = json.loads(pending_path.read_text()) if pending_path.exists() else {}
        if args.ack:
            snapshot = pending.get(args.ack)
            if snapshot is None:
                parser.error('unknown acknowledgement token')
            key = snapshot['pr']
            state[key] = snapshot['feedback']
            save(path, state)
            pending = {token: item for token, item in pending.items() if item['pr'] != key}
            save(pending_path, pending)
            return 0
        delay = args.interval
        while True:
            if args.watch and time.time() >= wait_until:
                return emit([])
            try:
                events = poll(repo['nameWithOwner'], login, state, pending,
                              args.interval, args.pr)
                if events and args.watch and time.time() >= until:
                    events = []
                if events:
                    save(pending_path, pending)
                    return emit(events)
                delay = args.interval
            except (subprocess.CalledProcessError, OSError, ValueError) as error:
                print(f'pr-fix: {error}', file=sys.stderr)
                if not args.watch:
                    return 1
                delay = min(max(delay * 2, 60), 3600)
            if not args.watch:
                return 0
            time.sleep(max(0, min(delay, wait_until - time.time())))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (subprocess.CalledProcessError, OSError, ValueError) as error:
        print(f'pr-fix: {error}', file=sys.stderr)
        sys.exit(1)
