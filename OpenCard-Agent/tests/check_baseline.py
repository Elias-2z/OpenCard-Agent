#!/usr/bin/env python3
"""Validate card registration/resource links. This does NOT compile ArkTS."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / 'examples/baseline-card'
MAIN = ROOT / 'entry/src/main'


def read(path):
    # Project .json5 deliberately uses strict JSON, requiring no external parser.
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    product = read(ROOT / 'build-profile.json5')['app']['products'][0]
    require(product['runtimeOS'] == 'OpenHarmony', 'Wrong runtimeOS')
    require(product['compileSdkVersion'] == product['compatibleSdkVersion'] == 20, 'Wrong SDK target')
    module = read(MAIN / 'module.json5')['module']
    require(module['deviceTypes'] == ['default'], 'Unexpected device types')
    extensions = [e for e in module['extensionAbilities'] if e['type'] == 'form']
    require(len(extensions) == 1, 'Exactly one form extension is required')
    extension = extensions[0]
    require((MAIN / extension['srcEntry']).is_file(), 'Missing form lifecycle source')
    require({'name': 'ohos.extension.form', 'resource': '$profile:form_config'} in extension['metadata'],
            'Missing form metadata')
    forms = read(MAIN / 'resources/base/profile/form_config.json')['forms']
    require(len(forms) == 1, 'Exactly one baseline card is required')
    form = forms[0]
    require(form['uiSyntax'] == 'arkts' and form['isDynamic'] is False, 'Expected static ArkTS card')
    require(form['supportDimensions'] == ['2*2'] and form['defaultDimension'] == '2*2', 'Wrong size')
    require(form['updateEnabled'] is False, 'Unexpected refresh')
    card = (MAIN / form['src']).read_text()
    for text in ['今日任务', '完成软件工程作业', '明天 18:00']:
        require(text in card, f'Missing fixed text: {text}')
    require('@Entry' in card and '@Component' in card, 'Missing card decorators')
    pages = read(MAIN / 'resources/base/profile/main_pages.json')['src']
    for page in pages:
        require((MAIN / 'ets' / (page + '.ets')).is_file(), f'Missing app page: {page}')
    require('widget/pages/WidgetCard' not in pages, 'Card must be registered through form_config')
    for ability in module['abilities']:
        require((MAIN / ability['srcEntry']).is_file(), 'Missing UIAbility source')
    resources = {'string': set(), 'color': set(), 'media': set(), 'profile': set()}
    for base in [ROOT / 'AppScope/resources/base', MAIN / 'resources/base']:
        for kind in ('string', 'color'):
            path = base / 'element' / f'{kind}.json'
            if path.is_file():
                resources[kind].update(item['name'] for item in read(path)[kind])
        for kind in ('media', 'profile'):
            resources[kind].update(p.stem for p in (base / kind).glob('*') if p.is_file())
    # Compiled profiles contain numeric resource IDs; validate source files only.
    source_files = list((ROOT / 'AppScope').rglob('*')) + list(MAIN.rglob('*'))
    for path in source_files:
        if path.is_file() and path.suffix in ('.json', '.json5', '.ets'):
            contents = path.read_text()
            for kind, name in re.findall(r'\$(string|color|media|profile):([A-Za-z0-9_]+)', contents):
                require(name in resources[kind], f'Unresolved resource in {path}: {kind}:{name}')
            for kind, name in re.findall(r"\$r\('app\.(color|string)\.([A-Za-z0-9_]+)'\)", contents):
                require(name in resources[kind], f'Unresolved ArkUI resource: {kind}.{name}')
    print('Static configuration checks passed. ArkTS compilation: NOT performed by this check.')


if __name__ == '__main__':
    main()
