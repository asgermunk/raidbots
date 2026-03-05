#!/usr/bin/env python3
"""
raidbots_submitter.py
---------------------
Submits split job JSONs to Raidbots using browser session cookie auth
(captured from browser DevTools), then saves a submission log with
the resulting report IDs.

Usage:
    # Submit all jobs using your session cookie:
    python raidbots_submitter.py ./jobs --cookie "raidsid=s%3A..."

    # Or submit a single job:
    python raidbots_submitter.py ./jobs --cookie "raidsid=s%3A..." --job job_001.json

    # Submit and then poll until all jobs complete:
    python raidbots_submitter.py ./jobs --cookie "raidsid=s%3A..." --poll

How to get your cookie:
    1. Open Firefox/Chrome DevTools (F12) -> Network tab
    2. Submit any sim on raidbots.com
    3. Find the POST request to raidbots.com/sim
    4. Right-click -> Copy as cURL
    5. Paste the full Cookie header value as --cookie argument

Output:
    ./jobs/submission_log.json   (report IDs, submission timestamps, status)

Notes:
    - Session cookies expire when you log out; re-capture if you get 401/403.
    - Raidbots rate-limits submissions; this script adds a delay between jobs.
    - Re-running will skip already-submitted jobs (tracked in submission_log.json).
    - Poll for completion with --poll before running the merger.
"""

import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone


RAIDBOTS_SIM_URL  = 'https://www.raidbots.com/sim'
RAIDBOTS_JOB_URL  = 'https://www.raidbots.com/api/job'
DEFAULT_DELAY_SECONDS = 3
POLL_INTERVAL_SECONDS = 10


def _make_headers(cookie: str) -> dict:
    """Browser-like headers matching the captured cURL."""
    return {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
        'Content-Type': 'application/json',
        'Origin': 'https://www.raidbots.com',
        'Referer': 'https://www.raidbots.com/simbot/topgear',
        'Sec-GPC': '1',
        'Connection': 'keep-alive',
        'Cookie': cookie,
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Priority': 'u=0',
    }


def post_sim(job_json: dict, cookie: str) -> dict:
    payload = json.dumps(job_json).encode('utf-8')
    req = urllib.request.Request(
        RAIDBOTS_SIM_URL,
        data=payload,
        headers=_make_headers(cookie),
        method='POST'
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'HTTP {e.code}: {body}')


def get_job_status(sim_id: str, cookie: str) -> dict:
    url = f'{RAIDBOTS_JOB_URL}/{sim_id}'
    req = urllib.request.Request(
        url,
        headers=_make_headers(cookie),
        method='GET'
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'HTTP {e.code}: {body}')


def load_submission_log(log_path: str) -> dict:
    if os.path.exists(log_path):
        with open(log_path) as f:
            return json.load(f)
    return {'submissions': {}}


def save_submission_log(log_path: str, log: dict):
    with open(log_path, 'w') as f:
        json.dump(log, f, indent=2)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def submit_jobs(jobs_dir: str, cookie: str, target_job=None,
                delay: int = DEFAULT_DELAY_SECONDS):
    manifest_path = os.path.join(jobs_dir, 'manifest.json')
    if not os.path.exists(manifest_path):
        print(f"ERROR: manifest.json not found in {jobs_dir}. Run the splitter first.", file=sys.stderr)
        sys.exit(1)

    with open(manifest_path) as f:
        manifest = json.load(f)

    log_path = os.path.join(jobs_dir, 'submission_log.json')
    log = load_submission_log(log_path)

    jobs = manifest['jobs']
    if target_job:
        jobs = [j for j in jobs if j['file'] == target_job]
        if not jobs:
            print(f"ERROR: Job '{target_job}' not found in manifest.", file=sys.stderr)
            sys.exit(1)

    print(f"Submitting {len(jobs)} job(s) to Raidbots...\n")

    for i, job_entry in enumerate(jobs):
        job_file = job_entry['file']
        job_path = os.path.join(jobs_dir, job_file)

        if job_file in log['submissions']:
            existing = log['submissions'][job_file]
            print(f"  SKIP {job_file} — already submitted (simId: {existing.get('simId')}, status: {existing.get('status', 'unknown')})")
            continue

        with open(job_path) as f:
            job_json = json.load(f)

        combo_count = job_entry.get('combo_count') or job_entry.get('estimated_combinations', '?')
        print(f"  Submitting {job_file} ({combo_count} combos)... ", end='', flush=True)
        try:
            resp = post_sim(job_json, cookie)
            sim_id = (resp.get('simId')
                      or resp.get('id')
                      or (resp.get('job') or {}).get('id'))
            report_url = f"https://www.raidbots.com/simbot/report/{sim_id}" if sim_id else None
            log['submissions'][job_file] = {
                'simId': sim_id,
                'report_url': report_url,
                'submitted_at': now_iso(),
                'status': 'submitted',
                'combo_names': job_entry.get('combo_names', []),
                'raw_response': resp
            }
            save_submission_log(log_path, log)
            print(f"OK — simId: {sim_id}")
            if report_url:
                print(f"         Report: {report_url}")
            try:
                os.remove(job_path)
            except OSError:
                pass
        except RuntimeError as e:
            print("FAILED")
            print(f"         Error: {e}", file=sys.stderr)
            log['submissions'][job_file] = {
                'simId': None,
                'submitted_at': now_iso(),
                'status': 'error',
                'error': str(e),
                'combo_names': job_entry.get('combo_names', [])
            }
            save_submission_log(log_path, log)

        if i < len(jobs) - 1:
            print(f"  Waiting {delay}s before next submission...")
            time.sleep(delay)

    print(f"\nSubmission log saved to {log_path}")


def poll_jobs(jobs_dir: str, cookie: str):
    log_path = os.path.join(jobs_dir, 'submission_log.json')
    log = load_submission_log(log_path)

    pending = [
        (file, entry) for file, entry in log['submissions'].items()
        if entry.get('simId') and entry.get('status') not in ('complete', 'error')
    ]

    if not pending:
        print("All jobs already complete (or none submitted yet).", flush=True)
        return

    print(f"Polling {len(pending)} job(s) until complete...\n", flush=True)

    while pending:
        still_pending = []
        for job_file, entry in pending:
            sim_id = entry['simId']
            try:
                status_resp = get_job_status(sim_id, cookie)
                job_obj = status_resp.get('job', status_resp)
                state = job_obj.get('state', 'unknown')
                stage = job_obj.get('stage', '')
                print(f"  {job_file} ({sim_id}): {state} {stage}", flush=True)

                if state == 'complete':
                    log['submissions'][job_file]['status'] = 'complete'
                    log['submissions'][job_file]['completed_at'] = now_iso()
                    log['submissions'][job_file]['result_url'] = \
                        f"https://www.raidbots.com/simbot/report/{sim_id}/data.json"
                elif state in ('error', 'failed'):
                    log['submissions'][job_file]['status'] = 'error'
                    log['submissions'][job_file]['error_state'] = status_resp
                else:
                    still_pending.append((job_file, entry))
            except RuntimeError as e:
                print(f"  {job_file}: poll error — {e}", flush=True)
                still_pending.append((job_file, entry))

        save_submission_log(log_path, log)
        pending = still_pending

        if pending:
            print(f"\n  {len(pending)} job(s) still running. Checking again in {POLL_INTERVAL_SECONDS}s...\n", flush=True)
            time.sleep(POLL_INTERVAL_SECONDS)

    print("\nAll jobs complete!", flush=True)
    print(f"Updated submission log: {log_path}", flush=True)
    print("Run raidbots_merger.py to aggregate results.", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description='Submit split Raidbots job JSONs using browser session cookie auth.'
    )
    parser.add_argument('jobs_dir', help='Directory containing job_*.json and manifest.json')
    parser.add_argument(
        '--cookie', required=True,
        help='Full Cookie header value from browser DevTools cURL capture'
    )
    parser.add_argument('--job', default=None,
                        help='Submit only this specific job file (e.g. job_001.json)')
    parser.add_argument('--delay', type=int, default=DEFAULT_DELAY_SECONDS,
                        help=f'Seconds between job submissions (default: {DEFAULT_DELAY_SECONDS})')
    parser.add_argument('--poll', action='store_true',
                        help='After submitting, poll until all jobs complete')

    args = parser.parse_args()
    submit_jobs(args.jobs_dir, args.cookie, target_job=args.job, delay=args.delay)

    if args.poll:
        print()
        poll_jobs(args.jobs_dir, args.cookie)


if __name__ == '__main__':
    main()
