"""Drive the checked-out app with Edge. All accounts and work products are temporary."""
from pathlib import Path
import argparse
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CASES = ('budget', 'valve', 'motion', 'rig', 'lanes', 'register', 'apollo')


def exercise(page):
    def click(selector):
        page.locator(selector).first.click(timeout=20000)
        page.wait_for_selector('#busy[hidden]', state='attached', timeout=540000)
        page.wait_for_timeout(100)
        error = page.locator('#dialog-error:visible,#login-error:visible,#toast.error:visible')
        if error.count():
            raise AssertionError(error.first.inner_text()[:250])

    def action(key):
        click('[data-do="' + key + '"]')

    def nav(page_id):
        if page_id in ('electronics', 'assistant', 'home', 'workflow', 'issues'):
            menu = 'tools' if page_id in ('electronics', 'assistant') else 'view'
            click('#bar [data-do="ws-menu"][data-key="' + menu + '"]')
            click('.dropdown [data-page="' + page_id + '"]')
        else:
            click('#rail [data-page="' + page_id + '"]')

    assert page.locator('.login-art .plane').count() == 4
    page.evaluate('''() => {
        window.entryCount = 0
        document.addEventListener('animationstart', e => {
            if (e.animationName === 'check-entry') window.entryCount++
        })
    }''')
    key = secrets.token_urlsafe(32)
    page.locator('#user').fill('review')
    page.locator('#password').fill(key)
    page.locator('#confirm-pass').fill(key)
    click('#login button')
    page.locator('#rail').wait_for()
    assert page.evaluate('''() => window.entryCount ===
        (matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1)''')
    assert page.locator('#bar').bounding_box()['height'] == 58
    action('about')
    assert '7 / 7' in page.locator('.readiness-table').inner_text()
    action('close')
    nav('electronics')
    assert '本机资料未接入' in page.locator('#modal').inner_text()
    action('close')

    for case in CASES:
        start = time.monotonic()
        action('catalog')
        options = page.locator('#modal [data-do="pick-sample"]')
        assert {row.get_attribute('data-key') for row in options.all()} == set(CASES)
        click(f'#modal [data-do="pick-sample"][data-key="{case}"]')
        action('table-create' if case == 'register' else 'copy-case')
        if case == 'register':
            page.locator('#table-body').wait_for(timeout=50000)
            click('.major[data-do="table-study"]')
            assert page.locator('tr[data-study]').count() == 7
            action('close')
        else:
            page.locator('#ide-split').wait_for(timeout=50000)
            page.frame_locator('#ide-text').locator('.view-line').first.wait_for(timeout=50000)
            page.locator('#ide-rendering[hidden]').wait_for(state='attached', timeout=50000)
            assert page.locator('#ide-graph').is_visible()
            assert page.locator('#ide-ai').is_visible()
            assert not page.locator('#ide-stale').is_visible()
            assert not page.locator('#talk-consent').is_checked()
            handles = page.locator('#ide-split .monaco-sash:visible')
            assert handles.count() == 2
            if case == 'budget':
                def widths():
                    return [page.locator(sel).bounding_box()['width']
                            for sel in ('#ide-code', '#ide-graph', '#ide-ai')]

                initial = widths()
                for handle, offset in [(0, 32), (1, -64)]:
                    box = handles.nth(handle).bounding_box()
                    x, y = box['x'] + box['width'] / 2, box['y'] + 120
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x + offset, y, steps=8)
                    page.mouse.up()
                assert widths() == [initial[0]+32, initial[1]-96, initial[2]+64]
                handles.first.dblclick()
                page.wait_for_timeout(150)
                assert widths() == initial
                click('#ide-tools [data-pane="explorer"]')
                assert handles.count() == 3
                click('#ide-tools [data-pane="explorer"]')
            click('#ws-icons [data-page="topology"]')
            page.locator('#ws-tabs [data-page="topology"].active').wait_for(timeout=50000)
            nav('workflow')
            page.locator('.workflow-stations').wait_for(timeout=50000)
        if case == 'budget':
            nav('home')
            assert page.locator('#model-graphic .node-shell[rx="6"]').count() == 4
            assert page.locator('#model-graphic .edge').count() == 3
            assert page.locator('#model-graphic .graph-node[aria-pressed="true"]').count() == 1
            nav('workflow')
            action('fork')
            page.locator('#entry').fill('改动功率预算')
            action('do-fork')
            for part, value, blocked in [('processor::demandWatts', '85', True),
                                         ('source::availableWatts', '140', False)]:
                nav('issues')
                click(f'.dg-choice[data-key="PowerBudget::{part}"]')
                page.locator(f'#dg-value[data-key="PowerBudget::{part}"]').fill(value)
                action('dg-preview')
                assert ('合稿仍受限制' in page.locator('#modal').inner_text()) == blocked
                page.locator('#note').fill('核对三路总功率及余量')
                action('save')
            nav('history')
        elif case in ('motion', 'valve'):
            nav('motion')
            expected = ('Bench' if case == 'motion' else 'Valve') + '::controller'
            assert page.locator('#motion-machine').input_value() == expected
        elif case == 'rig':
            nav('assistant')
            assert not page.locator('#talk-consent').is_checked()
            with page.expect_response(lambda r: r.url.endswith('/api') and
                                      r.request.post_data_json.get('op') == 'localEvidence',
                                      timeout=180000) as evidence:
                action('local-evidence')
            answer = evidence.value.json()
            record = answer.get('result', answer.get('data', answer))
            assert record['external'] is False and record['events'] and all(event['ok'] for event in record['events'])
            action('close')
            nav('topology')
            before = page.locator('#wi-map').get_attribute('viewBox')
            action('ws-search')
            page.locator('#ws-find').fill('采集源 采样位宽')
            click('#ws-results [aria-selected="true"]')
            field = page.locator('#qi-input')
            assert field.input_value() == '12'
            field.fill('16')
            action('qi-preview')
            assert '12 位 → 16 位' in page.locator('#note').input_value()
            click('#modal [data-do="close"]')
            assert field.input_value() == '16'
            assert page.locator('#wi-map .connection.bad').count() == 0
            action('qi-preview')
            click('#modal [data-do="save"]')
            assert page.locator('#wi-map .connection.bad').count() == 1
            assert page.locator('#wi-map').get_attribute('viewBox') == before
            action('qi-undo')
            click('#modal [data-do="save"]')
            assert '已撤销' in page.locator('.qi-saved').inner_text()
            assert page.locator('#wi-map .connection.bad').count() == 0
            assert page.locator('#wi-map').get_attribute('viewBox') == before
        elif case == 'lanes':
            nav('topology')
            assert page.locator('#wi-map .connection').count() == 8
        elif case == 'apollo':
            nav('issues')
            click('.nx-tabs [data-kind="端点"]')
            click('.nx-item:has-text("prepareForMissionPhaseOperations")')
            rows = page.locator('.ws-sources [data-do="source"]')
            assert rows.count() == 2
            assert rows.first.get_attribute('data-line') != rows.last.get_attribute('data-line')
            click('.dg-records [data-do="dg-mode"][data-mode="rule"]')
            click('[data-do="dg-mode"][data-mode="parameters"]')
            assert page.locator('.dg-table tbody tr').count() > 0
        print(f"PASS {case} ({time.monotonic() - start:.1f}s)", flush=True)
        click('.brand[data-do="projects"]')
    action('profile')
    action('stop')
    page.locator('[data-do="do-stop"]').first.click()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, default=ROOT / '.venv/Scripts/python.exe')
    args = parser.parse_args()
    if not args.python.is_file():
        sys.exit('Run setup.cmd or use --python to select the workbench interpreter.')
    with tempfile.TemporaryDirectory(prefix='nrts-ui-') as temp:
        folder = Path(temp)
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(('NRTS_', 'PYTHON', 'DESK_', 'SYSML', 'OPENAI_', 'CODEX_'))}
        env.update(PYTHONPATH=str(ROOT / 'v2'), NRTS_STUDIO_HOME=str(ROOT), TEMP=temp, TMP=temp,
                   NRTS_PROJECTS=str(folder / 'projects'))
        log = folder / 'server.log'
        with log.open('wb') as output:
            proc = subprocess.Popen([str(args.python.resolve()), '-P', '-B', '-s', '-X', 'utf8',
                                     '-m', 'nrts.engineering', '--no-flexo', '--no-browser'],
                                    cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            for _ in range(600):
                url = re.search(r'http://127\.0\.0\.1:\d+/\S*', log.read_text('utf8', errors='replace'))
                if url:
                    break
                if proc.poll() is not None:
                    raise RuntimeError('Workbench did not start. Run start.cmd --check.')
                time.sleep(.2)
            if not url or 'setup=' not in url.group(0):
                raise RuntimeError('Expected a fresh temporary workbench.')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel='msedge', headless=True,
                                             args=['--disable-background-networking', '--no-first-run'])
                page = browser.new_page(viewport={'width': 1680, 'height': 1120}, locale='zh-CN')
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(url.group(0), wait_until='domcontentloaded', timeout=150000)
                exercise(page)
                browser.close()
                assert not errors, errors
            assert proc.wait(timeout=40) == 0
            print('PASS temporary workbench stopped')
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


if __name__ == '__main__':
    main()

