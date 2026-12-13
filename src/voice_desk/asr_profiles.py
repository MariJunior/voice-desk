"""ASR recipes independent of the two existing Textual modes."""
import argparse
import hashlib
import json
from pathlib import Path
from desk_core import ROOT

PROFILES = {
    'gigaam-quality': {'backend': 'gigaam', 'model': 'v4_rnnt', 'vad': True, 'threads': 6},
    'gigaam-fast': {'backend': 'gigaam', 'model': 'v4_ctc', 'vad': True, 'threads': 6},
    'whisper-turbo': {'backend': 'whisper', 'model': 'turbo', 'vad': True, 'language': None},
    'whisper-medium': {'backend': 'whisper', 'model': 'medium', 'vad': True},
    'whisper-small': {'backend': 'whisper', 'model': 'small', 'vad': True},
}

def load_recipe(job, out, config):
    """Freeze the recipe on first execution; resuming never switches models."""
    path = out / 'processing-recipe.json'
    if path.exists():
        saved = json.loads(path.read_text(encoding='utf-8'))
        if (saved['fingerprint'] == job['fingerprint'] and saved['engine'] == job['engine']
                and (not job.get('asr_profile') or saved['recipe']['profile'] == job['asr_profile'])
                and bool(saved['recipe'].get('summary_requested',saved['recipe'].get('summary_config'))) == bool(job.get('summary'))
                and (not job.get('summary') or not job.get('summary_model') or saved['recipe'].get('summary_config',{}).get('model') == job['summary_model'])):
            return saved['recipe']
    profiles_path = ROOT / 'asr-config.json'
    profiles = json.loads(profiles_path.read_text(encoding='utf-8')) if profiles_path.exists() else {}
    profile = job.get('asr_profile') or profiles.get('modes', {}).get(job['engine'])
    # Existing stage checkpoints predate profiles. Preserve their original ASR
    # when resuming an old interrupted meeting after installing the upgrade.
    for checkpoint in ('transcript.json','checkpoint-aligned.json','checkpoint-transcribed.json'):
        candidate = out/checkpoint
        if not path.exists() and not job.get('asr_profile') and candidate.exists():
            previous = json.loads(candidate.read_text(encoding='utf-8'))
            if previous.get('fingerprint') == job['fingerprint'] and previous.get('engine') == job['engine']:
                profile = None
                config = {**config, 'model': previous.get('model', config.get('model','medium'))}
                break
    recipe = dict(PROFILES[profile]) if profile else {'backend': 'whisper', 'model': config.get('model', 'medium'), 'vad': True}
    recipe.update(profiles.get('options', {}))
    recipe['profile'] = profile or 'legacy'
    recipe['summary_requested'] = bool(job.get('summary'))
    recipe.setdefault('language', config.get('language', 'ru'))
    summary_path = ROOT/'summary-config.json'
    if job.get('summary') and summary_path.exists():
        recipe['summary_config'] = json.loads(summary_path.read_text(encoding='utf-8-sig'))
        if job.get('summary_model'):
            recipe['summary_config']['model'] = job['summary_model']
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps({'fingerprint': job['fingerprint'], 'engine': job['engine'], 'recipe': recipe}, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)
    return recipe

def cache_key(recipe):
    return hashlib.sha256(json.dumps(recipe, sort_keys=True).encode()).hexdigest()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Select ASR for NEW jobs; saved recipes remain unchanged.')
    parser.add_argument('--mode', choices=['fast', 'whisperx'])
    parser.add_argument('--profile', choices=list(PROFILES))
    parser.add_argument('--job', type=int, help='Override one waiting/draft/error/interrupted job')
    args = parser.parse_args()
    path = ROOT / 'asr-config.json'
    config = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'modes': {}}
    if args.job is not None:
        if not args.profile or args.mode:
            parser.error('--job requires --profile and cannot be combined with --mode')
        from desk_core import connect
        with connect() as db:
            changed = db.execute("UPDATE jobs SET asr_profile=? WHERE id=? AND status IN ('waiting','deferred','draft','error','interrupted')", (args.profile,args.job)).rowcount
        if not changed:
            parser.error('Job not found or already queued/running/done')
        print(f'Job {args.job}: {args.profile}')
    elif bool(args.mode) != bool(args.profile):
        parser.error('--mode and --profile must be used together')
    elif args.mode:
        config.setdefault('modes', {})[args.mode] = args.profile
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(config, indent=2), encoding='utf-8')
        tmp.replace(path)
    print(json.dumps({'active': config, 'profiles': PROFILES}, indent=2))
