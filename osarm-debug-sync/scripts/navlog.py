#!/usr/bin/env python3
"""只读收集 NavigationService 日志，重建 PPMd 解码器并汇总导航位姿。"""
import argparse
from collections import deque
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile


CACHE = Path.home() / '.cache/osarm-debug-sync/pdlog'
TIME = re.compile(r'^(\d\d):(\d\d):(\d\d) (\d{3})')
POSE = re.compile(r'pose_update pose_time=(-?\d+) localPose=\[([^]]+)\] globalPose=\[([^]]+)\]')
START = re.compile(r'move_start task_id=(\d+) req_id=(\d+)')
END = re.compile(r'move_end task_id=(\d+) req_id=(\d+)')
ANSI = re.compile(r'\x1b\[[0-9;]*m')


def run(args, **kwargs):
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def build_decoder(repo, cache):
    source = repo / 'src/main/jni/cppbase/pdLog/ppmd'
    include = repo / 'src/main/jni/cppbase/include/pdLog'
    c_sources = [source / (n + '.c') for n in
                 ('Alloc', 'CpuArch', 'Ppmd7', 'Ppmd7Dec', 'Ppmd7Enc', 'Ppmd8', 'Ppmd8Dec', 'Ppmd8Enc')]
    cpp_sources = [source / 'test.cpp', source / 'ppmdstream.cpp']
    inputs = c_sources + cpp_sources + sorted((include / 'ppmd').glob('*.h'))
    digest = hashlib.sha256(b'gcc-O2;g++-std=c++11-O2-include-cstdint;v1')
    for p in inputs:
        digest.update(str(p).encode())
        digest.update(p.read_bytes())
    stamp = digest.hexdigest()
    cache.mkdir(parents=True, exist_ok=True)
    exe, key = cache / 'pdlog', cache / 'source.sha256'
    if exe.is_file() and key.is_file() and key.read_text() == stamp:
        return exe
    with tempfile.TemporaryDirectory(prefix='build-', dir=cache) as tmp:
        work = Path(tmp)
        flags = ['-I' + str(include), '-I' + str(include / 'ppmd')]
        objects = []
        for src in c_sources:
            obj = work / (src.stem + '.o')
            run(['gcc', '-O2', *flags, '-c', src, '-o', obj], stdout=sys.stderr)
            objects.append(obj)
        output = work / 'pdlog'
        run(['g++', '-std=c++11', '-O2', '-include', 'cstdint', *flags,
             *cpp_sources, *objects, '-o', output], stdout=sys.stderr)
        output.replace(exe)
    key.write_text(stamp)
    return exe


def decode(source, output, decoder):
    if source.resolve() == output.resolve():
        raise ValueError('output must differ from the raw input')
    if not source.is_file():
        raise FileNotFoundError(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    run([decoder, '-d', source, output], stdout=sys.stderr)
    # 上游命令在部分错误下也返回 0，不能只信退出码。
    if not output.is_file() or output.stat().st_size == 0:
        raise ValueError('no decoded bytes; check input format and decoder, not evidence of no events')


def wall_ms(line):
    match = TIME.match(line)
    if not match:
        return None
    return sum(int(x) * unit for x, unit in zip(match.groups(), (3600000, 60000, 1000, 1)))


def summary(path):
    events = deque(maxlen=16)
    tasks, active = [], {}
    count, last_pose, last_pudu, localization = 0, None, None, None
    tokens = ('move_start ', 'move_end ', 'move_rejected ', 'stop_request ', 'executeTask',
              'execute task,', 'init done,', 'open failed:', 'opened:',
              'enable: OK', 'PERC_LINK', 'PERC_INIT_REJECT', 'UnsatisfiedLinkError',
              'reason=100', 'no complete feedback', '运动失败回传任务')
    with path.open(errors='replace') as stream:
        for raw in stream:
            line = ANSI.sub('', raw.rstrip())
            stamp = wall_ms(line)
            start = START.search(line)
            if start:
                # OSArm 任务独占；缺失终态的旧请求在新请求开始处停止计样，不编造终态。
                active.clear()
                record = {'task_id': int(start[1]), 'req_id': int(start[2]), 'start': line,
                          'end': None, 'pose_samples': 0, 'first_pose': None, 'last_pose': None,
                          'interval_ms_min': None, 'interval_ms_max': None,
                          'raw_time_nonincreasing': 0}
                tasks.append(record)
                active[(start[1], start[2])] = record
            match = POSE.search(line)
            if match:
                pose = {'log_time': line[:12] if stamp is not None else None,
                        'pose_time': int(match[1]),
                        'localPose': [float(x) for x in match[2].split(',')],
                        'globalPose': [float(x) for x in match[3].split(',')], 'line': line}
                count += 1
                last_pose = pose
                for record in active.values():
                    previous = record['last_pose']
                    if previous:
                        record['raw_time_nonincreasing'] += pose['pose_time'] <= previous['pose_time']
                        before = wall_ms(previous['line'])
                        if stamp is not None and before is not None:
                            delta = stamp - before
                            if delta < -43200000:
                                delta += 86400000
                            for key, fn in [('interval_ms_min', min), ('interval_ms_max', max)]:
                                old = record[key]
                                record[key] = delta if old is None else fn(old, delta)
                    record['pose_samples'] += 1
                    if record['first_pose'] is None:
                        record['first_pose'] = pose
                    record['last_pose'] = pose
            end = END.search(line)
            if end:
                record = active.pop((end[1], end[2]), None)
                if record is not None:
                    record['end'] = line
            if 'PuduOS get pose (' in line:
                match = re.search(r'get pose \(([^)]+)\)', line)
                if match:
                    last_pudu = {'pose': [float(x) for x in match[1].split(',')], 'line': line}
            if 'Localization Status Level' in line or 'Location: location status' in line:
                localization = line
            if not match_pose(line) and any(token in line for token in tokens):
                events.append(line)
    return {'decoded_log': str(path.resolve()), 'pose_update_count': count,
            'last_pose_update': last_pose, 'last_pudu_pose': last_pudu,
            'last_localization': localization, 'recent_events': list(events),
            'recent_tasks': tasks[-5:]}


def match_pose(line):
    return 'pose_update ' in line


def fetch(args, decoder):
    adb = [args.adb, '-s', args.serial]
    directory = args.remote_dir.rstrip('/')
    if not re.fullmatch(r'/[a-zA-Z0-9._-]+(?:/[a-zA-Z0-9._-]+)*', directory):
        raise ValueError('remote directory must be a simple absolute path')
    if set(directory.split('/')) & {'.', '..'}:
        raise ValueError('relative traversal is not allowed in the remote directory')
    result = run(adb + ['shell', f'ls -t {directory}/NavigationService*.pdlog 2>/dev/null | head -1'],
                 text=True, stdout=subprocess.PIPE)
    remote = PurePosixPath(result.stdout.strip())
    if remote.parent != PurePosixPath(directory) or not re.fullmatch(r'NavigationService[a-zA-Z0-9._-]*\.pdlog', remote.name):
        raise ValueError('no matching NavigationService .pdlog found; no directory-wide fallback')
    if args.out_dir:
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
    else:
        base = CACHE.parent / 'logs'
        base.mkdir(parents=True, exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix='navlog-', dir=base))
    raw = out / Path(remote).name
    run(adb + ['pull', remote, str(raw)], stdout=sys.stderr)
    decoded = raw.with_suffix('.decoded.log')
    decode(raw, decoded, decoder)
    report = summary(decoded)
    report.update({'serial': args.serial, 'remote_log': str(remote), 'raw_log': str(raw),
                   'collected_at_utc': datetime.now(timezone.utc).isoformat(),
                   'device_time': run(adb + ['shell', 'date'], text=True, stdout=subprocess.PIPE).stdout.strip()})
    output = out / 'summary.json'
    report['summary_file'] = str(output)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='command', required=True)
    for name in ('fetch', 'decode', 'build-decoder'):
        p = modes.add_parser(name)
        p.add_argument('--repo', type=Path, help='Path to an authorized OSArm checkout')
        p.add_argument('--cache-dir', type=Path, default=CACHE)
        if name != 'build-decoder':
            p.add_argument('--decoder', type=Path, help='Use an existing compatible decoder')
        if name == 'fetch':
            p.add_argument('--serial', required=True, help='ADB device identifier from adb devices')
            p.add_argument('--remote-dir', required=True, help='Absolute navigation log directory on that device')
            p.add_argument('--adb', default='adb')
            p.add_argument('--out-dir')
        elif name == 'decode':
            p.add_argument('input', type=Path)
            p.add_argument('--output', type=Path, required=True)
    p = modes.add_parser('summary')
    p.add_argument('input', type=Path)
    args = parser.parse_args()
    if args.command == 'summary':
        report = summary(args.input)
    else:
        decoder = getattr(args, 'decoder', None)
        if decoder is None:
            if args.repo is None:
                parser.error('--repo is required when building a decoder')
            decoder = build_decoder(args.repo, args.cache_dir)
        if args.command == 'build-decoder':
            report = {'decoder': str(decoder)}
        elif args.command == 'decode':
            decode(args.input, args.output, decoder)
            report = summary(args.output)
        else:
            report = fetch(args, decoder)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        sys.exit(1)
