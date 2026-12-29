"""A self-contained review page. Only generated graphics and escaped values are embedded."""
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent


def h(value):
    return escape(str(value), quote=True)


def frame(title, subtitle, body, active=False):
    style = (HERE / 'review.css').read_text(encoding='utf-8')
    script = (HERE / 'review.js').read_text(encoding='utf-8') if active else ''
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>{h(title)} · 多层设计</title><style>{style}</style></head>
<body><header><div class="brand"><b>NRTS</b><span>NeRd’s Terminal System<br>工程工作台</span></div>
<div class="name"><h1>{h(title)}</h1><small>{h(subtitle)}</small></div><mark>只读试验</mark></header>
<main>{body}</main><footer>仅用于比较算法。简化封装、未重铺的参考层和仿真结果均不能作为制板依据。</footer>
<script>{script}</script></body></html>'''


def tile(value, label):
    return f'<div class="tile"><b>{h(value)}</b><span>{h(label)}</span></div>'


def table(headings, rows):
    head = ''.join('<th>' + h(x) + '</th>' for x in headings)
    body = ''.join('<tr>' + ''.join('<td>' + h(x) + '</td>' for x in row) + '</tr>' for row in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def review(r, sheet, board, layers, study, revision):
    facts, stack = r['facts'], r['stack']
    gate = {'passed': '双内核电气预检通过', 'blocked': '电气预检拦截', 'error': '预检异常',
            'not-run': '未运行电气预检'}[r['preflight']]
    state = '走线几何通过' if board else '未生成板图'
    message = h(r.get('error', {}).get('message', ''))
    if message:
        message = '<div class="notice">' + message + '</div>'
    if stack['planes']:
        message += f'<p class="hint">预留 {stack["planes"]} 个地平面。当前仅显示走线与过孔，铺铜与回流连续性待复核。</p>'
    stats = tile(facts['parts'], '器件') + tile(facts['connectedPins'], '已接引脚')
    stats += tile(str(r.get('connected', '—')) + ' / ' + str(facts['networks']), '连通网络')
    stats += tile(r.get('vias', '—'), '贯通过孔')
    stats += tile(f"{r['lengthMm']:.3f}" if board else '—', '走线长度 · 毫米')
    sources = {'sheet': ('原理图', sheet)}
    if board:
        sources['board'] = ('基线板图', board)
    if revision:
        sources['revision'] = ('单孔试改', revision)
    tabs = ''.join(f'<button data-view="{key}">{title}</button>' for key, (title, _) in sources.items())
    templates = ''.join(f'<template id="src-{key}">{picture}</template>' for key, (_, picture) in sources.items())
    film = ''
    if layers:
        film = '<h2>铜层选择</h2><div class="layers"><button data-layer="">全部铜层</button>'
        for q in layers:
            info = '预留' if q['plane'] else q['name']
            film += (f'<button data-layer="{q["layer"]}" title="仅查看此层"><i style="background:{h(q["color"])}"></i>'
                     f'{h(q["code"])} · {h(info)}</button>')
        film += '</div>'
    aside = f'''<section class="rail"><h2>检查记录</h2><b>{h(stack["title"])}</b><p>{state}</p>
<p>{gate}</p>{message}{film}<h2>试验文件</h2>
<div class="links"><a href="Circuit.sysml">电路模型</a><a href="nets.json">网络表</a>
<a href="report.json">检查回执</a><a href="Schematic.svg">原理图</a>'''
    if board:
        aside += '<a href="Board.svg">板图</a><a href="geometry.json">几何证据</a>'
    if study:
        aside += '<a href="via-study.json">试移证据</a>'
    if revision:
        aside += '<a href="revision/Board.svg">试改板图</a>'
    if r.get('measurements') is not None:
        aside += '<a href="simulation.json">电气测量</a><a href="wiring.json">接点判据</a>'
    aside += '</div></section>'
    extra = ''
    locate = ''
    if study:
        trials = study['trials']
        index = study['selectedIndex']
        if index is None or not revision:
            extra += '<p class="hint">本次范围内未找到满足目标的单孔试改。</p>'
        else:
            chosen = trials[index]
            q = chosen['inputs']
            locate = (f'<button type="button" id="locate" data-pair="{chosen["via"]},{chosen["neighbor"]}">'
                      f'定位 V{chosen["via"]} 与 V{chosen["neighbor"]}</button>')
            extra += (f'<p class="hint">选中 V{chosen["via"]} · {h(chosen["net"])}，'
                      f'试移 {q["movement"]:.2f} 毫米。与 V{chosen["neighbor"]} 的中心距从 '
                      f'{chosen["initialPitch"]:.3f} 增至 {q["holePitch"]:.3f} 毫米。该数值只表示孔距。</p>')
        if trials:
            extra += '<details><summary>单孔试移 · ' + str(len(trials)) + ' 次</summary>'
            extra += table(['孔对', '位移 · 毫米', '中心距 · 毫米', '连通', '几何问题', '试验目标'],
                           [(f"V{q['via']} / V{q['neighbor']}", q['inputs']['movement'],
                             f"{q['inputs']['holePitch']:.4f}", q['connected'], q['inputs']['geometryFailures'],
                             '满足' if q['valid'] else '未满足') for q in trials]) + '</details>'
    if r.get('failedChecks'):
        extra += '<h2>超限测量</h2>' + table(['测量', '数值', '下限', '上限', '单位'],
            [(v['label'], v['measured'], v['low'], v['high'], v['unit']) for v in r['failedChecks']])
    if r.get('attempts'):
        extra += '<details><summary>布线记录 · ' + str(len(r['attempts'])) + ' 轮</summary>'
        extra += table(['种子', '搜索轮数', '未连通网络或错误', '几何问题', '过孔', '长度 · 毫米'],
                       [(q['seed'], q.get('passes', '—'), q.get('error') or '、'.join(q['unrouted']) or '无',
                         sum(q.get('geometricFindings', {}).values()) if 'passes' in q else '—',
                         q.get('vias', '—'), q.get('length', '—')) for q in r['attempts']]) + '</details>'
    if layers:
        extra += '<details><summary>基线铜层 · ' + str(len(layers)) + ' 层</summary>'
        extra += table(['物理层', '用途', '线段', '网络', '长度 · 毫米', '下方介质 · 毫米'],
                       [(v['code'], '预留地平面' if v['plane'] else v['name'], v['segments'], v['networks'],
                         f"{v['length']:.3f}", v['dielectricBelowMm'] or '—') for v in layers])
        extra += '<p class="links">' + ''.join(f'<a href="{h(v["file"])}">{h(v["code"])} 图纸</a>'
                                                 for v in layers) + '</p></details>'
    content = f'''<div class="stats">{stats}</div><div class="layout">
<section class="canvas"><div class="bar"><div class="tabs">{tabs}</div>{locate}<div class="tools">
<button id="out" aria-label="缩小">−</button><button id="fit">适配</button><button id="in" aria-label="放大">＋</button>
</div></div><div id="field" tabindex="0" aria-label="图纸，滚轮缩放，拖动平移"></div>
<div class="bar"><form id="search"><input id="key" aria-label="搜索网络、器件或过孔" list="names" placeholder="网络 / 位号 / 过孔" autocomplete="off">
<datalist id="names"></datalist><button>定位</button><button type="button" id="clear">清除</button></form>
<output id="tip" aria-live="polite">点选高亮 · 滚轮缩放 · 拖动平移</output></div></section>{aside}</div>
{extra}{templates}'''
    return frame(r['title'], stack['key'] + '   /   模型 ' + r['modelHash'][:12], content, True)


def comparison(records):
    title = records[0]['title']
    rows = []
    for r in records:
        s = r['stack']
        key = h(s['key'])
        cells = [s['count'], s['planes'], '几何通过' if r['status'] == 'preview' else '已拦截',
                 str(r.get('connected', '—')) + ' / ' + str(r['facts']['networks']),
                 r.get('vias', '—'), r.get('lengthMm', '—'), r.get('error', {}).get('message', '')]
        rows.append(f'<tr><td><a href="{key}/index.html">{key} ↗</a></td>' +
                    ''.join('<td>' + h(x) + '</td>' for x in cells) + '</tr>')
    headings = ('方案', '铜层', '预留地层', '试验状态', '连通网络', '过孔', '走线长度 · 毫米', '说明')
    content = ('<p class="hint">同一器件布局，逐个层叠重新布线。选择方案查看图纸和检查记录。'
               '搜索未通过只表示本轮预算内未找到合格解。</p><div class="scroll"><table><thead><tr>' +
               ''.join('<th>' + h(x) + '</th>' for x in headings) + '</tr></thead><tbody>' +
               ''.join(rows) + '</tbody></table></div><p><a href="report.json">完整比较记录 ↗</a></p>')
    return frame(title, '固定布局   /   ' + str(len(records)) + ' 种层叠', content)
