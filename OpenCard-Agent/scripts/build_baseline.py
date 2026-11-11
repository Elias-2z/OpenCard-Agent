#!/usr/bin/env python3
"""Run the real Hvigor build if prerequisites exist. Never install tools."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / 'examples/baseline-card'
LOGS = ROOT / 'docs/logs'


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S-%f')
    log = LOGS / f'build-{stamp}.log'
    result = {'time': stamp, 'timezone': 'Asia/Shanghai', 'status': 'BLOCKED',
              'compiler_executed': False, 'project': str(PROJECT), 'log': log.name}
    reasons = []
    hvigor = os.environ.get('HVIGORW') or shutil.which('hvigorw')
    if not hvigor or not Path(hvigor).is_file() or not os.access(hvigor, os.X_OK):
        reasons.append('Missing executable hvigorw; set HVIGORW to the official tool path.')
    if not shutil.which('node'):
        reasons.append('Node.js is unavailable in PATH.')
    java_home = os.environ.get('JAVA_HOME')
    java = str(Path(java_home) / 'bin/java') if java_home else shutil.which('java')
    try:
        probe = subprocess.run([java, '-version'], capture_output=True, text=True, timeout=15) if java else None
        if not probe or probe.returncode:
            reasons.append('No usable Java runtime. Use the selected DevEco bundled JBR.')
    except (OSError, subprocess.TimeoutExpired):
        reasons.append('Java runtime probe failed.')
    sdk_value = os.environ.get('OHOS_SDK_HOME')
    if not sdk_value:
        reasons.append('OHOS_SDK_HOME is not set to a complete OpenHarmony SDK root.')
    else:
        sdk = Path(sdk_value)
        for component in ('ets', 'js', 'toolchains'):
            metadata = sdk / '20' / component / 'oh-uni-package.json'
            try:
                data = json.loads(metadata.read_text())
                if str(data.get('apiVersion')) != '20':
                    reasons.append(f'API mismatch: {metadata}')
                result.setdefault('sdk_components', {})[component] = data
            except (OSError, ValueError):
                reasons.append(f'Missing/invalid SDK metadata: {metadata}')
        versions = {(item.get('version'), item.get('releaseType'))
                    for item in result.get('sdk_components', {}).values()}
        if len(versions) > 1:
            reasons.append('SDK components have mixed versions/release types.')
        # Both the script and Hvigor must use the same SDK root.
        properties = PROJECT / 'local.properties'
        expected = f'sdk.dir={sdk.resolve()}'
        if not properties.is_file() or expected not in properties.read_text().splitlines():
            reasons.append(f'local.properties must contain exactly this line: {expected}')
    command = [hvigor or 'hvigorw', '--mode', 'module', '-p', 'product=default',
               '-p', 'module=entry@default', '-p', 'buildMode=debug', 'assembleHap']
    result['command'] = command
    with log.open('x') as stream:
        stream.write(f'Time (Asia/Shanghai): {stamp}\nCWD: {PROJECT}\n')
        stream.write(f'Planned command: {shlex.join(command)}\n')
        if reasons:
            result['reasons'] = reasons
            stream.write('BLOCKED: compiler was NOT executed.\n' + '\n'.join(reasons) + '\n')
        else:
            stream.flush()
            started = time.time()
            result['compiler_executed'] = True
            try:
                completed = subprocess.run(command, cwd=PROJECT, stdout=stream,
                                           stderr=subprocess.STDOUT, timeout=600)
                result['exit_code'] = completed.returncode
                result['status'] = 'FAIL'
                if completed.returncode == 0:
                    artifacts = []
                    for hap in (PROJECT / 'entry/build/default/outputs/default').glob('*.hap'):
                        if hap.stat().st_mtime < started:
                            continue
                        with zipfile.ZipFile(hap) as archive:
                            names = archive.namelist()
                            if 'module.json' in names and any(n.endswith('.abc') for n in names):
                                module = json.loads(archive.read('module.json'))['module']
                                if any(e.get('type') == 'form' for e in module.get('extensionAbilities', [])):
                                    artifacts.append(str(hap.relative_to(ROOT)))
                    result['artifacts'] = artifacts
                    if artifacts:
                        result['status'] = 'PASS'
                    else:
                        result['reasons'] = ['Hvigor exited 0 but no new HAP with bytecode and form extension was verified.']
            except (OSError, subprocess.TimeoutExpired, zipfile.BadZipFile, ValueError, KeyError) as error:
                result['status'] = 'FAIL'
                result['reasons'] = [str(error)]
            stream.write('\nResult: ' + json.dumps(result, ensure_ascii=False) + '\n')
    (LOGS / f'build-{stamp}.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'PASS': 0, 'FAIL': 1, 'BLOCKED': 2}[result['status']]


if __name__ == '__main__':
    sys.exit(main())
