"""Offline transcription with the relaxed 16 GB memory guard.

Runs the same installed lyra SheetSage2/MERT pipeline and arguments as
``mlx-yue transcribe`` but enters GPUExecution with measure.LOW_MEMORY_GUARD
(used by Studio's Low Memory generation). The CLI only uses the strict guard,
which aborts immediately on transient warn-level macOS memory pressure (2).
"""
import argparse
import json
from pathlib import Path
import sys


def probe():
    from lyra.measure import GPUExecution, LOW_MEMORY_GUARD  # noqa: F401
    from lyra.transcription.pipeline import transcribe  # noqa: F401
    print("ok")
    return 0


def run(args):
    from lyra.measure import GPUExecution, LOW_MEMORY_GUARD
    from lyra.transcription.pipeline import transcribe

    with GPUExecution(memory_budget_gib=args.memory_budget_gib, **LOW_MEMORY_GUARD) as guard:
        def cancelled():
            guard.check()
            return False

        result = transcribe(args.audio, args.output, model_path=args.model, base_model=args.base_model,
                            offline=args.offline, cache_dir=args.cache_dir, task=args.task,
                            preset=args.preset, max_seconds=args.max_seconds, cancelled=cancelled,
                            progress=None if args.quiet else lambda value: print(json.dumps(value), file=sys.stderr))
        guard.check()
    print(json.dumps({k: result[k] for k in ('status', 'backend', 'duration_seconds', 'truncated', 'elapsed_seconds')}, indent=2))
    if result['status'] != 'complete':
        raise RuntimeError(f"Transcription produced no usable ABC: {result.get('abc_error')}")
    return int(result['truncated'])


def parser():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('audio', type=Path, nargs='?')
    p.add_argument('--output', type=Path)
    p.add_argument('--model', default='m-a-p/SheetSage2')
    p.add_argument('--base-model', default='m-a-p/MERT-v2-FullSong')
    p.add_argument('--offline', action='store_true')
    p.add_argument('--cache-dir', default='models/hf-cache')
    p.add_argument('--task', choices=('full', 'melody-full', 'melody-vocal'), default='melody-full')
    p.add_argument('--preset', choices=('default', 'paper'), default='default')
    p.add_argument('--max-seconds', type=float)
    p.add_argument('--memory-budget-gib', type=float, default=24)
    p.add_argument('--quiet', action='store_true')
    p.add_argument('--check', action='store_true', help='verify installed lyra imports and exit')
    return p


def main():
    p = parser()
    args = p.parse_args()
    if not args.check and (args.audio is None or args.output is None):
        p.error('audio and --output are required')
    try:
        return probe() if args.check else run(args)
    except Exception as error:
        print(f'{type(error).__name__}: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
