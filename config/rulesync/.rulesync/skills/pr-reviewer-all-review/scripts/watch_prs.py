#!/usr/bin/env python3
"""Wait for PRs matching a search query, or check given PRs, and return unseen PRs grouped by stack."""
import argparse
import fcntl
import hashlib
import json
import math
import os
import re
from pathlib import Path
import subprocess
import sys
import time

ERRORS = (subprocess.CalledProcessError, OSError, ValueError, KeyError, TypeError)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def stack_of(repo, number):
    # Stacks API returns 404 when the PR is not stacked or Stacked PRs is disabled.
    result = subprocess.run(['gh', 'api', f'repos/{repo}/stacks?pull_request={number}'],
                            capture_output=True, text=True, check=False)
    if result.returncode != 0:
        if 'HTTP 404' in result.stderr:
            return None
        sys.stderr.write(result.stderr)
        raise subprocess.CalledProcessError(result.returncode, result.args, stderr=result.stderr)
    stacks = json.loads(result.stdout or '[]')
    return stacks[0] if stacks else None


def save(path, state):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(state))
    temporary.replace(path)


def search(repo, query, warned):
    if query is None:
        return []
    pulls = json.loads(run('gh', 'pr', 'list', '--repo', repo, '--state', 'open',
                           '--search', query, '--limit', '1000',
                           '--json', 'number,title,url,author,isDraft'))
    if len(pulls) >= 1000 and not warned:
        warned.append(True)
        print('pr-reviewer-all-review: 1000 件の上限に達した。条件を絞らないと残りの PR を見落とす',
              file=sys.stderr)
    return pulls


def view(repo, refs):
    pulls, numbers = [], set()
    for ref in refs:
        match = (re.fullmatch(r'#?(\d+)', ref)
                 or re.fullmatch(rf'https://github\.com/{re.escape(repo)}/pull/(\d+)(?:[/?#]\S*)?', ref, re.IGNORECASE))
        if not match:
            print(f'pr-reviewer-all-review: skip {ref} (not a PR of {repo})', file=sys.stderr)
            continue
        if int(match[1]) in numbers:
            continue
        numbers.add(int(match[1]))
        result = subprocess.run(['gh', 'pr', 'view', match[1], '--repo', repo,
                                 '--json', 'number,title,url,author,isDraft,state'],
                                capture_output=True, text=True, check=False)
        if result.returncode != 0:
            # Skip only refs that do not exist; auth or network failures must still fail the check.
            if 'Could not resolve to a PullRequest' in result.stderr:
                print(f'pr-reviewer-all-review: skip {ref} (no such PR in {repo})', file=sys.stderr)
                continue
            sys.stderr.write(result.stderr)
            raise subprocess.CalledProcessError(result.returncode, result.args, stderr=result.stderr)
        pr = json.loads(result.stdout)
        if pr['state'] == 'OPEN':
            pulls.append(pr)
    return pulls


def poll(repo, login, pulls, seen, pending, interval, stacks, source):
    events = {}
    now = time.time()
    for pr in pulls:
        if pr['number'] in seen or pr['isDraft'] or (pr.get('author') or {}).get('login') == login:
            continue
        # A watcher run is bounded by --max-wait, so stale stack membership is short-lived.
        if pr['number'] not in stacks:
            stacks[pr['number']] = stack_of(repo, pr['number'])
        stack = stacks[pr['number']]
        key = f'stack-{stack["number"]}' if stack else f'pr-{pr["number"]}'
        event = events.setdefault(key, {
            'stack': stack['number'] if stack else None,
            'stack_prs': [p['number'] for p in stack['pull_requests']] if stack else [pr['number']],
            'source': source,
            'prs': []})
        event['prs'].append({'number': pr['number'], 'title': pr['title'], 'url': pr['url'],
                             'author': (pr.get('author') or {}).get('login')})
    result = []
    for event in events.values():
        numbers = sorted(p['number'] for p in event['prs'])
        token = hashlib.sha256(json.dumps(numbers).encode()).hexdigest()
        # Redeliver an unacknowledged group only after an interval so that an
        # unanswered question is asked again without returning on every call.
        if now - pending.get(token, {}).get('delivered', 0) < interval:
            continue
        pending[token] = {'prs': numbers, 'delivered': now}
        result.append({**event, 'ack': token})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-w', '--watch', action='store_true', help='wait silently until matching PRs appear')
    parser.add_argument('--condition', required=True,
                        help='watch condition as given by the user; separates the state of each condition')
    parser.add_argument('--query', help='gh search query to watch')
    parser.add_argument('--prs', nargs='+', metavar='PR',
                        help='check these PR numbers or URLs once instead of watching')
    parser.add_argument('--interval', type=int, default=300, help='seconds (default: 300)')
    limit = parser.add_mutually_exclusive_group()
    limit.add_argument('--hours', type=float, default=9, help='stop watching after this many hours (default: 9)')
    limit.add_argument('--until', type=float, metavar='EPOCH', help='stop watching at this time (from a previous output)')
    parser.add_argument('--max-wait', type=int, default=5400,
                        help='return within this many seconds even without matches (default: 5400)')
    parser.add_argument('--ack', metavar='TOKEN', help='mark the PRs of a delivered event as handled')
    args = parser.parse_args()
    if args.prs and args.watch:
        parser.error('--prs cannot be used with --watch')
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
    identity = hashlib.sha256(f'{repo["url"]}:{login}:{args.condition}'.encode()).hexdigest()
    root = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'pr-reviewer-all-review'
    root.mkdir(parents=True, exist_ok=True)
    path = root / f'{identity}.json'
    pending_path = root / f'{identity}.pending.json'
    with (root / f'{identity}.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error('another watcher is already running for this repository/account/condition')
        seen = set(json.loads(path.read_text())) if path.exists() else set()
        pending = json.loads(pending_path.read_text()) if pending_path.exists() else {}
        if args.ack:
            snapshot = pending.pop(args.ack, None)
            if snapshot is None:
                parser.error('unknown acknowledgement token')
            seen.update(snapshot['prs'])
            save(path, sorted(seen))
            save(pending_path, {token: item for token, item in pending.items()
                                if not seen.issuperset(item['prs'])})
            return 0
        delay = args.interval
        stacks, warned = {}, []
        while True:
            if args.watch and time.time() >= wait_until:
                return emit([])
            try:
                name = repo['nameWithOwner']
                pulls = view(name, args.prs) if args.prs else search(name, args.query, warned)
                events = poll(name, login, pulls, seen, pending, args.interval, stacks,
                              'external' if args.prs else 'github')
                if events and args.watch and time.time() >= until:
                    events = []
                if events or args.prs:
                    save(pending_path, pending)
                    return emit(events)
                delay = args.interval
            except ERRORS as error:
                print(f'pr-reviewer-all-review: {error}', file=sys.stderr)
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
    except ERRORS as error:
        print(f'pr-reviewer-all-review: {error}', file=sys.stderr)
        sys.exit(1)
