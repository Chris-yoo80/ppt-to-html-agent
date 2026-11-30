"""Build a self-contained HTML presentation from an agent-authored JSON outline."""
import argparse
import base64
import html
import json
import re
from pathlib import Path

import copy

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules also load under python -I
from deck_model import composed_tree, validate_deck

ASSETS = Path(__file__).resolve().parent.parent / 'assets'


def runtime_deck(deck):
    """Deck data as the player receives it: composed scenes become validated element trees, never raw markup."""
    runtime = copy.deepcopy(deck)
    for scene in runtime['scenes']:
        if 'html' in scene:
            scene['body'] = composed_tree(scene)
            del scene['html']
    runtime.pop('css', None)
    runtime.pop('review', None)  # review data belongs to a saved copy, not a fresh build
    return runtime


def third_party_notices(deck):
    """License notices for bundled free assets the deck actually uses (Lucide icons, ColorBrewer colors)."""
    design = ASSETS / 'design'
    text = json.dumps([deck.get('css', ''), [scene.get('html', '') for scene in deck['scenes']]], ensure_ascii=False).lower()
    notices = ''
    if 'lucide' in text:
        notices += '\n\nThird-party icons: Lucide (lucide.dev)\n' + (design / 'LICENSE-lucide.txt').read_text(encoding='utf-8')
    palettes = json.loads((design / 'palettes.json').read_text(encoding='utf-8'))['colorbrewer']
    # Greys, white and black are too common to signal ColorBrewer use.
    brewer = {color for schemes in palettes.values() for name, sizes in schemes.items() if name != 'Greys'
              for colors in sizes.values() for color in colors} - {'#ffffff', '#000000'}
    if len(brewer & set(re.findall(r'#[0-9a-f]{6}', text))) >= 3:
        notices += ('\n\nThis product includes color specifications and designs developed by Cynthia Brewer (http://colorbrewer.org/).\n'
                    + (design / 'LICENSE-colorbrewer.txt').read_text(encoding='utf-8'))
    return notices


POLITE_ENDING = re.compile(r'(니다|세요|십시오|해요|에요|예요)[.!?]?\s*$')


def style_warnings(deck):
    """Korean slide text should read as 개조식 (noun or ~임/~함 endings), not 합니다체 sentences."""
    if deck.get('language', 'ko') != 'ko':
        return []
    found = []
    for scene in deck['scenes']:
        for field in ('title', 'lead', 'message'):
            text = (scene.get(field) or '').replace('**', '')
            if POLITE_ENDING.search(text):
                found.append(f"{scene['id']}.{field}: {text[-24:]}")
    return found


def build(deck, notes=True):
    validate_deck(deck)
    if not notes:  # a copy to hand out: presenter notes are data inside the file, so leave them out
        deck = copy.deepcopy(deck)
        for scene in deck['scenes']:
            scene.pop('notes', None)
    data = json.dumps(runtime_deck(deck), ensure_ascii=False, allow_nan=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    css = '\n'.join((ASSETS / name).read_text(encoding='utf-8') for name in ('player.css', 'motion.css', 'components.css', 'themes.css'))
    if deck.get('css'):
        css += '\n/* deck css (validated: no imports or remote URLs) */\n' + deck['css']
    js = (ASSETS / 'player.js').read_text(encoding='utf-8')
    if deck.get('settings', {}).get('review', True):
        # In-browser edit and memo modes; set settings.review to false to ship a read-only deck.
        css += '\n' + (ASSETS / 'editor.css').read_text(encoding='utf-8')
        js += '\n' + (ASSETS / 'editor.js').read_text(encoding='utf-8')
    english=deck.get('language')=='en'
    a4=deck.get('settings', {}).get('page')=='a4'
    supplement_ui=''
    supplement_button=''
    if deck.get('supplements'):
        css+='\n'+(ASSETS/'supplements.css').read_text(encoding='utf8')
        js+='\n'+(ASSETS/'supplements.js').read_text(encoding='utf8')
        supplement_button='<button id="open-supplements" type="button">'+('Additional resources' if english else '추가 자료')+'</button>'
        supplement_ui='<dialog id="supplements-dialog" aria-labelledby="supplements-title"><header><strong id="supplements-title">'+('Additional resources' if english else '추가 자료')+'</strong><nav id="supplement-tabs" aria-label="'+('Resource selection' if english else '추가 자료 선택')+'"></nav><button id="close-supplements" type="button">'+('Back to presentation ×' if english else '발표로 돌아가기 ×')+'</button></header><iframe id="supplement-frame" title="'+('Additional analysis' if english else '추가 분석 화면')+'" sandbox="allow-scripts allow-downloads allow-forms allow-modals"></iframe></dialog>'
    license_text = (ASSETS.parent / 'LICENSE').read_text(encoding='utf-8')
    font_legal = ''
    if deck.get('settings', {}).get('font') == 'story':
        fonts = ASSETS / 'fonts'
        for weight, style in [(400, 'regular'), (700, 'bold')]:
            encoded = base64.b64encode((fonts / f'story-sans-{style}.woff2').read_bytes()).decode('ascii')
            css += f'\n@font-face{{font-family:"Story Sans";font-style:normal;font-weight:{weight};font-display:swap;src:url(data:font/woff2;base64,{encoded}) format("woff2")}}'
        css += '\n:root{font-family:"Story Sans","Malgun Gothic","Apple SD Gothic Neo",sans-serif;font-synthesis:none}'
        font_notice = (fonts / 'NOTICE.txt').read_text(encoding='utf-8') + '\n' + (fonts / 'OFL.txt').read_text(encoding='utf-8')
        font_legal = '<template id="font-license"><pre>' + html.escape(font_notice) + '</pre></template>'
    legal_notice = ('Copyright (c) 2026 Chris-yoo80. Embedded runtime from PPT to HTML Agent.\n'
                    'This completed presentation may be shared under the Presentation Output Exception.\n'
                    'Retain this notice and the license below. Standalone tool redistribution follows the Package terms.\n\n'
                    + license_text + third_party_notices(deck)).replace('--', '- -')
    return f'''<!doctype html>
<!--
{legal_notice}
-->
<html lang="{'en' if english else 'ko'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(deck['title'])}</title><style>{css}</style></head>
<body class="theme-{html.escape(deck.get('settings', {}).get('theme', 'default'))}">{font_legal}<nav id="chapter-nav" aria-label="{'Chapters' if english else '장 바로가기'}"></nav><main id="viewport" aria-label="{'Presentation' if english else '발표 화면'}"><section id="stage" aria-label="{'Current scene' if english else '현재 발표 장면'}"></section></main>
<nav class="controls" aria-label="{'Presentation controls' if english else '발표 조작'}"><button id="prev" type="button" aria-label="{'Previous step' if english else '이전 단계'}">←</button>
<span id="position" role="status" aria-live="polite"></span><button id="next" type="button" aria-label="{'Next step' if english else '다음 단계'}">→</button>
<button id="play" type="button" aria-pressed="false">{'Autoplay' if english else '자동 재생'}</button><button id="replay" type="button">{'Restart' if english else '처음부터'}</button>
<button id="open-outline" type="button" aria-haspopup="dialog">{'Contents' if english else '목차'}</button><button id="bookmark-current" type="button">{'Mark question' if english else '질문 표시'}</button><button id="open-bookmarks" type="button" aria-haspopup="dialog">{'Question list' if english else '질문 목록'}</button><button id="return-bookmark" type="button" disabled>{'Return to question' if english else '질문 복귀'}</button><button id="return-origin" type="button" hidden>{'↩ Back' if english else '↩ 돌아가기'}</button>
<button id="fullscreen" type="button">{'Fullscreen' if english else '전체 화면'}</button><button id="presenter" type="button">{'Presenter' if english else '발표자 화면'}</button><button id="print" type="button">{'Print / PDF' if english else '인쇄 / PDF'}</button>{supplement_button}<span class="keyhint">{'← → Steps · G Contents · B Mark · R Return · P Presenter' if english else '← → 단계 · G 목차 · B 질문 표시 · R 복귀 · P 발표자'}</span></nav>
<dialog id="outline-dialog" class="jump-dialog" aria-labelledby="outline-title"><header><strong id="outline-title">{'Contents and steps' if english else '목차와 단계'}</strong><button id="outline-close" type="button" aria-label="{'Close contents' if english else '목차 닫기'}">×</button></header><div id="outline-list"></div></dialog>
<dialog id="bookmarks-dialog" class="jump-dialog" aria-labelledby="bookmarks-title"><header><strong id="bookmarks-title">{'Question bookmarks' if english else '질문 북마크'}</strong><button id="bookmarks-close" type="button" aria-label="{'Close question bookmarks' if english else '질문 북마크 닫기'}">×</button></header><div id="bookmarks-list"></div></dialog>
{supplement_ui}
<aside id="print-toolbar" aria-label="{'Print preview' if english else '인쇄 미리보기'}"><p>{('All scenes · all reveals · ' + ('A4 landscape' if a4 else 'one slide per page') + '. Select Save as PDF in the print dialog. Supporting resources print separately.') if english else ('전체 장면 · 모든 설명 단계 · ' + ('A4 가로' if a4 else '슬라이드 크기 그대로 한 장씩') + '. 인쇄 창에서 PDF 저장을 선택하세요. 추가 자료는 별도로 출력합니다.')}</p><button id="print-confirm" type="button">{'Print / Save as PDF' if english else '인쇄 / PDF로 저장'}</button><button id="print-close" type="button">{'Back to presentation' if english else '발표로 돌아가기'}</button></aside>
<p class="sr-only" id="announcement" role="status" aria-live="polite"></p>
<script type="application/json" id="deck-data">{data}</script><script>{js}</script></body></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='scene JSON, authored by the agent')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--supplement',action='append',default=[],metavar='LABEL=FILE',help='Explicitly embed a reviewed supporting HTML; repeat for more resources')
    parser.add_argument('--no-notes',action='store_true',help='leave presenter notes out (for a copy you hand out)')
    args = parser.parse_args()
    try:
        deck=json.loads(args.input.read_text(encoding='utf-8-sig'))
        for index,value in enumerate(args.supplement):
            label,separator,filename=value.partition('=')
            if not separator or not label.strip():raise ValueError('--supplement expects LABEL=FILE')
            deck.setdefault('supplements',[]).append({'id':f'additional-{index+1}','label':label,'html':Path(filename).read_text(encoding='utf-8-sig')})
        output = build(deck, notes=not args.no_notes)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding='utf-8', newline='\n')
    except (ValueError, OSError) as error:
        parser.exit(1, f'Build failed: {error}\n')
    print(f'Built {args.output} ({len(output.encode("utf-8")):,} bytes)')
    warnings = style_warnings(deck)
    if warnings:
        print(f'Style: {len(warnings)} Korean title/lead/message line(s) end in 합니다체; rewrite as 개조식 (~임/~함, noun ending):')
        for line in warnings[:12]:
            print('  -', line)


if __name__ == '__main__':
    main()
