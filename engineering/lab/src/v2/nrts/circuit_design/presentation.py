"""Offline review and local jobs share one renderer. Untrusted strings are inert."""
from __future__ import annotations
from pathlib import Path
import json
WEB=Path(__file__).with_name('web')
def safe_json(val):
    return (json.dumps(val,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            .replace('&',r'\u0026').replace('<',r'\u003c').replace('>',r'\u003e')
            .replace('\u2028',r'\u2028').replace('\u2029',r'\u2029'))
def page(data,session=None):
    def concat(names):
        return '\n'.join((WEB/n).read_text(encoding='utf8')for n in names)
    template=concat(['page.html'])
    css=concat(['style.css','panels.css'])
    css+='\n'+(WEB.parents[1]/'ui/system.css').read_text('utf8')
    js=concat([f'{n}.js'for n in ('shell','canvas','panels','inspect','simulation','actions','events')])
    # JSON.parse avoids object-literal special handling of pins such as __proto__.
    return template.replace('/*__STYLES__*/',css).replace('/*__CLIENT__*/',js).replace(
        '/*__SESSION__*/null',safe_json(session)).replace('/*__BUNDLE__*/null',
        'JSON.parse('+safe_json(safe_json(data))+')')
