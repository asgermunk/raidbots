#!/usr/bin/env python3
"""
raidbots_merger.py
------------------
Aggregates result JSONs from multiple Raidbots Top Gear jobs and produces
a unified ranked list of gear combinations by mean DPS.

Usage:
    # Download results automatically using submission_log.json:
    python raidbots_merger.py ./jobs --api-key YOUR_API_KEY

    # Or point at a directory of already-downloaded result JSONs:
    python raidbots_merger.py ./jobs --results-dir ./results

Output:
    ranked_results.json   — full ranked combo data
    ranked_results.csv    — ranked table (combo name, mean DPS, error, diff vs baseline)

Notes:
    - Combo 1 (base actor) is the baseline in every job; the merger
      takes the mean of its DPS across all jobs for the baseline value.
    - All other combos are ranked globally by mean DPS.
    - mean_error from SimC is ±2 standard deviations of the mean (~95% CI).
"""

import argparse
import csv
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone


RAIDBOTS_RESULT_URL = 'https://www.raidbots.com/reports/{sim_id}/data.json'


# ---------------------------------------------------------------------------
# Download helpers
# ---------------------------------------------------------------------------

def fetch_result_json(sim_id: str, api_key: str = None, cookie: str = None) -> dict:
    url = RAIDBOTS_RESULT_URL.format(sim_id=sim_id)
    headers = {}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'
    if cookie:
        headers['Cookie'] = cookie
        headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0'
    req = urllib.request.Request(url, headers=headers, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'HTTP {e.code} fetching {url}: {body}')


def download_results(jobs_dir: str, api_key: str, results_dir: str, cookie: str = None) -> list[str]:
    """Download all complete result JSONs. Returns list of saved file paths."""
    log_path = os.path.join(jobs_dir, 'submission_log.json')
    if not os.path.exists(log_path):
        print(f"ERROR: submission_log.json not found in {jobs_dir}.", file=sys.stderr)
        sys.exit(1)

    with open(log_path) as f:
        log = json.load(f)

    os.makedirs(results_dir, exist_ok=True)
    result_files = []

    for job_file, entry in log['submissions'].items():
        sim_id = entry.get('simId')
        status = entry.get('status')

        if not sim_id:
            print(f"  SKIP {job_file} — no simId recorded (submission may have failed)")
            continue
        if status not in ('complete', 'submitted'):
            print(f"  SKIP {job_file} — status is '{status}' (error). Skipping.")
            continue

        result_filename = job_file.replace('.json', '_result.json')
        result_path = os.path.join(results_dir, result_filename)

        if os.path.exists(result_path):
            print(f"  CACHED {job_file} -> {result_filename}")
            result_files.append(result_path)
            continue

        print(f"  Downloading {job_file} (simId: {sim_id})... ", end='', flush=True)
        try:
            result = fetch_result_json(sim_id, api_key=api_key, cookie=cookie)
            with open(result_path, 'w') as f:
                json.dump(result, f)
            print(f"OK -> {result_filename}")
            result_files.append(result_path)
        except RuntimeError as e:
            print(f"FAILED — {e}")

    return result_files


# ---------------------------------------------------------------------------
# Result extraction
# ---------------------------------------------------------------------------

def extract_combos_from_result(result_json: dict) -> tuple[dict | None, list[dict]]:
    """
    Extract base actor DPS and profileset combo results from a Raidbots result JSON.

    Returns:
        base_actor: dict with name, mean, mean_error
        combos: list of dicts with name, mean, mean_error, median, iterations, etc.
    """
    sim = result_json.get('sim', {})
    players = sim.get('players', [])
    profilesets = sim.get('profilesets', {})

    base_actor = None
    if players:
        player = players[0]
        cd = player.get('collected_data', {})
        dps = cd.get('dps', {})
        base_actor = {
            'name': player.get('name', 'Base Actor'),
            'mean': dps.get('mean'),
            'mean_error': dps.get('mean_error'),
            'median': dps.get('median'),
            'iterations': cd.get('total_iterations'),
            'is_base': True
        }

    combos = []
    for r in profilesets.get('results', []):
        combos.append({
            'name': r.get('name'),
            'mean': r.get('mean'),
            'mean_error': r.get('mean_error'),
            'median': r.get('median'),
            'stddev': r.get('stddev'),
            'first_quartile': r.get('first_quartile'),
            'third_quartile': r.get('third_quartile'),
            'iterations': r.get('iterations'),
            'is_base': False
        })

    return base_actor, combos


# ---------------------------------------------------------------------------
# Merge and rank
# ---------------------------------------------------------------------------

def build_simid_map(jobs_dir: str) -> dict:
    """Map result filename (e.g. job_001_result.json) -> simId from submission log."""
    log_path = os.path.join(jobs_dir, 'submission_log.json')
    if not os.path.exists(log_path):
        return {}
    with open(log_path) as f:
        log = json.load(f)
    return {
        job_file.replace('.json', '_result.json'): entry.get('simId')
        for job_file, entry in log.get('submissions', {}).items()
    }


def merge_results(result_files: list[str]) -> dict:
    """
    Merge results from multiple result JSONs.
    Returns a merged result dict with all combos ranked by mean DPS.
    """
    all_combos = []
    base_dps_readings = []
    jobs_processed = 0

    for path in result_files:
        with open(path) as f:
            result = json.load(f)

        base_actor, combos = extract_combos_from_result(result)

        if base_actor and base_actor['mean'] is not None:
            base_dps_readings.append(base_actor['mean'])

        for combo in combos:
            if combo['mean'] is not None:
                combo['source_file'] = os.path.basename(path)
                all_combos.append(combo)

        jobs_processed += 1
        base_dps_str = f"{base_actor['mean']:.1f}" if base_actor and base_actor['mean'] else 'N/A'
        print(f"  Loaded {path}: {len(combos)} combos (base DPS: {base_dps_str})")

    if not all_combos:
        print("ERROR: No combo results found across all result files.", file=sys.stderr)
        sys.exit(1)

    # Baseline: average of Combo 1's DPS across all jobs (each job ran it independently)
    baseline_dps = sum(base_dps_readings) / len(base_dps_readings) if base_dps_readings else None

    # Each job produces combos named "Combo 2", "Combo 3", etc.
    # These represent *different* enhancements across jobs, so scope dedup by source file.
    # Rename each combo to "J{n}/Combo X" so they are unique and traceable in the output.
    seen = {}
    for combo in all_combos:
        src = combo.get('source_file', '')
        # Extract job number from filename (job_003_result.json -> 3)
        try:
            job_num = int(src.split('_')[1])
            combo['name'] = f"J{job_num}/{combo['name']}"
        except (IndexError, ValueError):
            combo['name'] = f"{src}/{combo['name']}"
        key = (src, combo['name'])
        if key not in seen or (combo['iterations'] or 0) > (seen[key]['iterations'] or 0):
            seen[key] = combo

    ranked = sorted(seen.values(), key=lambda c: c['mean'], reverse=True)

    # Annotate with diff vs baseline
    for combo in ranked:
        if baseline_dps and combo['mean'] is not None:
            combo['diff_vs_baseline'] = combo['mean'] - baseline_dps
            combo['diff_pct'] = (combo['diff_vs_baseline'] / baseline_dps) * 100
        else:
            combo['diff_vs_baseline'] = None
            combo['diff_pct'] = None

    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'jobs_merged': jobs_processed,
        'total_combos': len(ranked),
        'baseline_dps': baseline_dps,
        'baseline_sources': len(base_dps_readings),
        'ranked_combos': ranked
    }


# ---------------------------------------------------------------------------
# Output formatters
# ---------------------------------------------------------------------------

def write_json(merged: dict, path: str):
    with open(path, 'w') as f:
        json.dump(merged, f, indent=2)
    print(f"JSON results: {path}")


def write_csv(merged: dict, path: str):
    ranked = merged['ranked_combos']
    baseline = merged.get('baseline_dps')

    fieldnames = ['rank', 'name', 'mean_dps', 'mean_error', 'diff_vs_baseline',
                  'diff_pct', 'median', 'iterations']

    with open(path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for i, combo in enumerate(ranked, 1):
            writer.writerow({
                'rank': i,
                'name': combo['name'],
                'mean_dps': f"{combo['mean']:.1f}" if combo['mean'] else '',
                'mean_error': f"{combo['mean_error']:.1f}" if combo.get('mean_error') else '',
                'diff_vs_baseline': f"{combo['diff_vs_baseline']:+.2f}" if combo.get('diff_vs_baseline') is not None else '',
                'diff_pct': f"{combo['diff_pct']:+.3f}%" if combo.get('diff_pct') is not None else '',
                'median': f"{combo['median']:.1f}" if combo.get('median') else '',
                'iterations': combo.get('iterations', '')
            })

    print(f"CSV  results: {path}")


def print_summary(merged: dict, top_n: int = None, simid_map: dict = None):
    ranked = merged['ranked_combos']
    baseline = merged.get('baseline_dps')

    print(f"\n{'='*70}")
    print(f"  MERGED RESULTS — {merged['total_combos']} combos from {merged['jobs_merged']} job(s)")
    if baseline:
        print(f"  Baseline (Combo 1 avg): {baseline:,.0f} DPS")
    print(f"{'='*70}")
    print(f"  {'Rank':<5} {'Combo':<30} {'Mean DPS':>12} {'±Error':>10} {'vs Base':>10}")
    print(f"  {'-'*5} {'-'*30} {'-'*12} {'-'*10} {'-'*10}")

    display_list = ranked if top_n is None else ranked[:top_n]
    for i, combo in enumerate(display_list, 1):
        mean = f"{combo['mean']:,.1f}" if combo['mean'] else 'N/A'
        err = f"±{combo['mean_error']:.1f}" if combo.get('mean_error') else ''
        diff = f"{combo['diff_pct']:+.2f}%" if combo.get('diff_pct') is not None else ''
        print(f"  {i:<5} {combo['name']:<30} {mean:>12} {err:>10} {diff:>10}")

    if top_n is not None and len(ranked) > top_n:
        print(f"  ... and {len(ranked) - top_n} more (see full output files)")

    if ranked and simid_map:
        top = ranked[0]
        sim_id = simid_map.get(top.get('source_file', ''))
        if sim_id:
            print(f"\n  Top combo report: https://www.raidbots.com/simbot/report/{sim_id}")

    print(f"{'='*70}\n")


def _cleanup_run(jobs_dir: str):
    """Remove intermediate files after a successful merge."""
    import shutil
    results_dir = os.path.join(jobs_dir, 'results')
    if os.path.isdir(results_dir):
        shutil.rmtree(results_dir)
    for name in ('manifest.json', 'submission_log.json'):
        path = os.path.join(jobs_dir, name)
        if os.path.exists(path):
            os.remove(path)
    print("Cleaned up intermediate files.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description='Merge Raidbots Top Gear results into a unified ranked list.'
    )
    parser.add_argument('jobs_dir', help='Directory with manifest.json and submission_log.json')
    parser.add_argument('--api-key', default=None,
                        help='Raidbots API key (to download results automatically)')
    parser.add_argument('--cookie', default=None,
                        help='Browser session cookie (alternative to --api-key)')
    parser.add_argument('--results-dir', default=None,
                        help='Directory containing already-downloaded result JSONs '
                             '(skips download if provided)')
    parser.add_argument('--output-dir', default=None,
                        help='Where to write ranked_results.json/.csv (default: jobs_dir)')
    parser.add_argument('--top', type=int, default=None,
                        help='Limit summary output to top N combos (default: show all)')

    args = parser.parse_args()

    output_dir = args.output_dir or args.jobs_dir
    os.makedirs(output_dir, exist_ok=True)

    # Determine result files
    if args.results_dir:
        # User pointed at pre-downloaded results
        results_dir = args.results_dir
        result_files = sorted([
            os.path.join(results_dir, f)
            for f in os.listdir(results_dir)
            if f.endswith('_result.json') or (f.endswith('.json') and 'result' in f)
        ])
        if not result_files:
            print(f"ERROR: No result JSON files found in {results_dir}", file=sys.stderr)
            sys.exit(1)
        print(f"Using {len(result_files)} pre-downloaded result file(s) from {results_dir}\n")
    elif args.api_key or args.cookie:
        # Download from Raidbots
        results_dir = os.path.join(args.jobs_dir, 'results')
        print(f"Downloading results to {results_dir}...\n")
        result_files = download_results(args.jobs_dir, args.api_key, results_dir, cookie=args.cookie)
        if not result_files:
            print("ERROR: No results could be downloaded.", file=sys.stderr)
            sys.exit(1)
    else:
        # Try to find results locally in the jobs dir
        result_files = sorted([
            os.path.join(args.jobs_dir, f)
            for f in os.listdir(args.jobs_dir)
            if f.endswith('_result.json')
        ])
        if not result_files:
            print("ERROR: No result files found. Provide --api-key to download them, "
                  "or --results-dir to point at existing files.", file=sys.stderr)
            sys.exit(1)
        print(f"Found {len(result_files)} local result file(s)\n")

    # Merge
    print("Merging results...\n")
    merged = merge_results(result_files)
    simid_map = build_simid_map(args.jobs_dir)

    # Write outputs
    json_out = os.path.join(output_dir, 'ranked_results.json')
    csv_out = os.path.join(output_dir, 'ranked_results.csv')
    write_json(merged, json_out)
    write_csv(merged, csv_out)

    # Print summary
    print_summary(merged, top_n=args.top, simid_map=simid_map)

    # Clean up intermediate files now that ranked output is written
    _cleanup_run(args.jobs_dir)


if __name__ == '__main__':
    main()
