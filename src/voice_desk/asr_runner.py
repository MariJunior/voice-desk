"""Isolated GigaAM + Silero inference. All timestamps use ORIGINAL audio time."""
import argparse
import hashlib
import json
import time
from pathlib import Path

def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)

def speech_regions(wav, recipe):
    from silero_vad import load_silero_vad, get_speech_timestamps
    rate = 16000
    if recipe.get('vad', True):
        vad = load_silero_vad(onnx=True)
        spans = get_speech_timestamps(wav, vad, sampling_rate=rate,
            threshold=recipe.get('vad_threshold', .35), min_silence_duration_ms=500,
            speech_pad_ms=250, max_speech_duration_s=24)
    else:
        spans = [{'start': i, 'end': min(len(wav), i+24*rate)} for i in range(0, len(wav), 24*rate)]
    # Keep a hard cap even when changing VAD versions/configuration.
    return [{'start': i, 'end': min(span['end'], i+25*rate)}
            for span in spans for i in range(span['start'], span['end'], 25*rate)]

def run(request):
    import torch
    import gigaam
    import soundfile as sf
    recipe = request['recipe']
    torch.set_num_threads(recipe.get('threads', 6))
    source = Path(request['source'])
    cache = Path(request['cache'])
    cache.mkdir(parents=True, exist_ok=True)
    wav = gigaam.load_audio(str(source))
    regions = speech_regions(wav, recipe)
    speech_seconds = sum(r['end']-r['start'] for r in regions)/16000
    print(f'Silero VAD: {len(wav)/16000:.1f}s original, {speech_seconds:.1f}s speech, {len(regions)} chunks', flush=True)
    save(cache/'vad-regions.json', {'fingerprint': request['fingerprint'], 'recipe': recipe, 'regions': regions,
         'original_seconds': len(wav)/16000, 'speech_seconds': speech_seconds})
    if not regions:
        raise RuntimeError('Silero VAD: speech not found; source file is unchanged. Try vad=false.')
    model = gigaam.load_model(recipe['model'], device='cpu', fp16_encoder=False,
                              download_root=request['models'])
    rows = []
    for index, region in enumerate(regions):
        identity = hashlib.sha256(json.dumps([request['fingerprint'], recipe, region], sort_keys=True).encode()).hexdigest()[:20]
        checkpoint = cache/f'chunk-{index:06d}-{identity}.json'
        if checkpoint.exists():
            rows.extend(json.loads(checkpoint.read_text(encoding='utf-8')))
            print(f'Checkpoint {index+1}/{len(regions)}', flush=True)
            continue
        start, end = region['start']/16000, region['end']/16000
        temporary = cache/'current.wav'
        sf.write(temporary, wav[region['start']:region['end']].numpy(), 16000, subtype='PCM_16')
        result = model.transcribe(str(temporary), word_timestamps=True)['e2e']
        words = [{'word': w.text, 'start': start+w.start, 'end': min(end, start+w.end)} for w in result.words or []]
        segment = [{'start': start, 'end': end, 'text': result.text, 'words': words}] if result.text.strip() else []
        save(checkpoint, segment)
        rows.extend(segment)
        print(f'{recipe["model"]}: chunk {index+1}/{len(regions)}, original time {end:.1f}s', flush=True)
    (cache/'current.wav').unlink(missing_ok=True)
    save(Path(request['output']), {'segments': rows, 'language': recipe.get('language', 'ru')})

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('request', type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    run(json.loads(args.request.read_text(encoding='utf-8')))
    print(f'ASR wall seconds: {time.monotonic()-started:.1f}', flush=True)
