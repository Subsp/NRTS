"""Generate the Monarch vocabulary from an extracted OpenSysML v0.14.1 VSIX."""
import json
import sys
from pathlib import Path

ext = Path(sys.argv[1])
assert json.loads((ext/'package.json').read_text())['version'] == '0.14.1'
terms = {}
for lang in ('sysml', 'kerml'):
    repo = json.loads((ext/'syntaxes'/(lang+'.tmLanguage.json')).read_text())['repository']
    words = set()
    for section, value in repo.items():
        if section.startswith('keywords-') or section == 'constants':
            words.update(value['match'].split('(?:',1)[1].split(')',1)[0].split('|'))
    assert all(word.isidentifier() for word in words)
    terms[lang] = sorted(words)
out = Path(__file__).resolve().parents[2]/'v2/nrts/engineering/web/source-words.js'
out.write_text('// Adapted from Open-MBEE/OpenSysML v0.14.1 syntaxes (Apache-2.0).\n'
               '// Changed to keyword lists by tools/editor-deps/language.py.\n'
               'export const words = '+json.dumps(terms, indent=2)+'\n')
