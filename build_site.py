def format_html(soup):
    from bs4 import Tag, Comment, Doctype
    inline = {'a', 'b', 'em', 'img', 'small', 'span', 'strong', 'input', 'label', 'button'}
    def render(node, depth=0):
        pad = '    ' * depth
        if isinstance(node, Comment):
            return ''
        if isinstance(node, Doctype):
            return '<!DOCTYPE html>'
        if not isinstance(node, Tag):
            return pad + str(node) if str(node).strip() else ''
        raw = str(node)
        children = [child for child in node.contents if not isinstance(child, Comment)]
        tags = [child for child in children if isinstance(child, Tag)]
        has_text = any(not isinstance(child, Tag) and str(child).strip() for child in children)
        layout = node.name in {'nav', 'header', 'fieldset'} or bool(set(node.get('class', [])) & {'choices', 'order-choices', 'match-col', 'hero-actions', 'hero-stats', 'route-items', 'nation-grid', 'avatar-buttons', 'chapter-next', 'certificate-achievements', 'challenge-header', 'activity-actions'})
        if not tags or has_text or node.name in inline or (not layout and all(child.name in inline for child in tags)):
            return pad + raw
        opening = raw[:len(raw) - len(node.decode_contents()) - len('</' + node.name + '>')]
        closing = '</' + node.name + '>'
        lines = [render(child, depth + 1) for child in children]
        return pad + opening + '\n' + '\n'.join(line for line in lines if line) + '\n' + pad + closing
    return '\n'.join(line for node in soup.contents if (line := render(node))) + '\n'

from pathlib import Path
from bs4 import BeautifulSoup
from html import escape
import json, re
root = Path(__file__).parent
info = json.loads((root / 'content.json').read_text(encoding='utf-8'))
soup = BeautifulSoup((root / 'index.html').read_text(encoding='utf-8'), 'html.parser')
e = lambda value: escape(str(value), quote=True)

def render_task(task, chapter):
    kind = task['kind']
    tid = e(task['id'])
    cid = e(chapter['id'])
    title = {'single': 'Выбери ответ', 'multi': 'Выбери несколько', 'match': 'Найди пары', 'order': 'Расставь по порядку'}[kind]
    guide = e(json.dumps(task.get('guide', {}), ensure_ascii=False, separators=(',', ':')))
    if kind in ('single', 'multi'):
        opts = task['options']
        if len(opts) < 3:
            raise ValueError('At least three options: ' + task['id'])
        buttons = []
        for i, item in enumerate(opts):
            attr = 'data-correct="' + str(bool(item['correct'])).lower() + '"' if kind == 'single' else 'aria-pressed="false"'
            letter = ('АБВГДЕ'[i] if i < 6 else str(i + 1)) if kind == 'single' else '□'
            buttons.append(f'''<button class="choice" data-choice="{i}" {attr} type="button"><span aria-hidden="true" class="letter">{letter}</span>{e(item['label'])}</button>''')
        answers = ','.join((str(i) for i, x in enumerate(opts) if x['correct']))
        if not answers or (kind == 'single' and ',' in answers):
            raise ValueError('Invalid answers: ' + task['id'])
        if kind == 'single':
            area = '<div aria-label="Варианты ответа" class="choices" role="group">' + ''.join(buttons) + '</div>'
        else:
            area = f'<div aria-label="Выбери все подходящие варианты" class="choices multi-choices" data-answer="{answers}" role="group">' + ''.join(buttons) + '</div><button class="small-button check-answer" data-action="check-multi" type="button">Проверить выбор</button>'
    elif kind == 'match':
        pairs = task['pairs']
        if not pairs or [str(x['key']) for x in pairs] != [str(i) for i in range(len(pairs))]:
            raise ValueError('Pair keys must be consecutive: ' + task['id'])

        def col(side, label, items):
            return f'<div aria-label="{label}" class="match-col" role="group">' + ''.join((f'''<button class="pair-option" data-key="{e(x['key'])}" data-side="{side}" type="button">{e(x[side])}</button>''' for x in items)) + '</div>'
        area = '<p class="activity-note">Сначала нажми карточку слева, затем соответствующую справа.</p><div class="matching">' + col('left', 'Названия', pairs) + col('right', 'Описания', reversed(pairs)) + f'</div><div aria-live="polite" class="match-summary">Соединено 0 из {len(pairs)}</div>'
    else:
        steps = task['steps']
        if not steps or sorted((x['position'] for x in steps)) != list(range(len(steps))):
            raise ValueError('Invalid step positions: ' + task['id'])
        area = '<p class="activity-note">Нажимай шаги в правильном порядке. Если ошибёшься, попробуй снова.</p><div aria-label="Шаги в случайном порядке" class="order-choices" role="group">' + ''.join((f'''<button class="choice order-item" data-step="{x['position']}" type="button"><span aria-hidden="true" class="order-number">○</span>{e(x['label'])}</button>''' for x in reversed(steps))) + f'</div><div aria-live="polite" class="order-progress">Шаг 1 из {len(steps)}</div>'
    return BeautifulSoup(f'''<article class="challenge" data-kind="{kind}" data-task="{tid}" data-elik-guide="{guide}" id="challenge-{tid}" tabindex="-1"><header class="challenge-header"><span class="challenge-type">{title}</span><span aria-label="Выполнено" class="checkmark" hidden>✓ Готово</span></header><h4>{e(task['question'])}</h4><div class="challenge-area">{area}</div><div class="activity-actions"><p class="inline-task-hint" id="inline-hint-{tid}" role="status" aria-live="polite" hidden></p><button aria-controls="elik-mentor-{cid}" aria-label="Попросить подсказку у Элика" class="hint-toggle" type="button">💡 Спросить Элика</button></div><p aria-live="polite" class="feedback" role="status"></p><p class="explanation" hidden>{e(task['explanation'])}</p></article>''', 'html.parser').article
ids = set()
total = 0
nation_totals = {}
for ch in info['chapters']:
    cid = ch['id']
    section = soup.select_one('[data-screen="' + cid + '"]')
    if not section:
        raise ValueError('Missing chapter ' + cid)
    if not ch['tasks']:
        raise ValueError('Empty chapter ' + cid)
    section.select_one('.chapter-hero p').string = ch['introduction']
    section.select_one('.story-card > p').string = ch['discovery']
    for key, selector in [('visual', '.topic-visual:not(.topic-visual-secondary)'), ('extraVisual', '.topic-visual-secondary')]:
        data = ch.get(key)
        figure = section.select_one(selector)
        if not data:
            if figure:
                figure.decompose()
            continue
        if not figure:
            figure = BeautifulSoup('<figure class="topic-visual"><img decoding="async" loading="lazy" width="274" height="274"><figcaption><span class="topic-visual-overline">Из экскурсии</span><span class="topic-visual-caption"></span></figcaption></figure>', 'html.parser').figure
            if key == 'extraVisual':
                figure['class'].append('topic-visual-secondary')
            section.select_one('.story-card').append(figure)
        figure.img['src'] = data['src']
        figure.img['alt'] = data['alt']
        figure.select_one('.topic-visual-caption').string = data['caption']
    for block in section.select('.challenge'):
        block.decompose()
    anchor = section.select_one('.chapter-next')
    for task in ch['tasks']:
        if task['id'] in ids:
            raise ValueError('Duplicate task ' + task['id'])
        ids.add(task['id'])
        anchor.insert_before(render_task(task, ch))
    count = len(ch['tasks'])
    total += count
    nation = cid.split('-')[0]
    nation_totals[nation] = nation_totals.get(nation, 0) + count
    section.select_one('[data-chapter-label]').string = f'0/{count} выполнено'
    tile = soup.select_one('[data-chapter-link="' + cid + '"] small')
    if tile:
        tile.string = f'{count} ' + ('задание' if count % 10 == 1 and count % 100 != 11 else 'задания' if 2 <= count % 10 <= 4 and (not 12 <= count % 100 <= 14) else 'заданий') + ' · интерактив'
    badge = soup.select_one('[data-badge-count="' + cid + '"]')
    if badge:
        badge.string = f'0 из {count}'
for nation, count in nation_totals.items():
    soup.select_one('[data-nation="' + nation + '"]').string = f'0/{count}'
for node in soup.select('[data-done-count]'):
    node.string = f'0 из {total}'
for node in soup.select('.hero-stats span'):
    if 'задан' in node.get_text():
        node.string = f'{total} заданий'
for node in soup.select('.certificate-achievements b,.certificate-seal b'):
    if node.parent.get_text(strip=True).endswith(('заданий', 'открытий')):
        node.string = str(total)
for node in soup.select('.passport-footer p,.about-block p'):
    if node.string:
        node.string = re.sub('\\b\\d+ (?=интерактивных заданий|заданий появляется|заданий /)', str(total) + ' ', node.string)
    if node.string and 'Прогресс =' in node.string:
        node.string = re.sub('/ \\d+ ×', f'/ {total} ×', node.string)
route = soup.select_one('#screen-route .page-intro')
if len({len(ch['tasks']) for ch in info['chapters']}) > 1 or any((len(ch['tasks']) != 2 for ch in info['chapters'])):
    route.string = 'У каждого народа — пять разделов с заданиями. Начинай с любого, возвращайся к пройденному, собирай отметки.'
meta = soup.select_one('meta[name="description"]')
meta['content'] = re.sub('\\d+ заданий', f'{total} заданий', meta['content'])
html = re.sub('(?is)^(?:\\s*<!doctype\\s+html\\s*>\\s*)+', '<!doctype html>\n', str(soup))
(root / 'index.html').write_text(format_html(soup), encoding='utf-8')
print('Updated index.html:', len(info['chapters']), 'sections,', total, 'tasks')
