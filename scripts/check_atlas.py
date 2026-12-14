"""Проверяет локальный атлас в Chromium и при необходимости сохраняет снимок."""

import argparse
import base64
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from websocket import create_connection


ROOT = Path(__file__).resolve().parents[1]


def check(chromium, screenshot):
    """Открывает file://, проверяет карту, фильтры, карточки и две ширины экрана."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        process = subprocess.Popen(
            [chromium, '--headless', '--disable-gpu', '--disable-background-networking',
             '--disable-extensions', '--no-first-run', '--remote-debugging-port=0',
             '--remote-allow-origins=http://localhost', f'--user-data-dir={profile}', 'about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            port_file = Path(profile, 'DevToolsActivePort')
            for _ in range(100):
                if port_file.exists():
                    break
                assert process.poll() is None, 'Chromium завершился до запуска проверки'
                time.sleep(.1)
            port = port_file.read_text().splitlines()[0]
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=10) as response:
                page = json.load(response)[0]
            socket = create_connection(page['webSocketDebuggerUrl'], origin='http://localhost', timeout=10)
            try:
                exercise(socket, screenshot)
            finally:
                socket.close()
        finally:
            process.terminate()
            process.wait(timeout=10)


def exercise(socket, screenshot):
    """Проверяет поведение элементов страницы через протокол Chromium DevTools."""
    errors = []
    sequence = 0

    def call(method, **params):
        nonlocal sequence
        sequence += 1
        socket.send(json.dumps(dict(id=sequence, method=method, params=params)))
        while True:
            event = json.loads(socket.recv())
            if event.get('method') == 'Runtime.exceptionThrown':
                errors.append(event['params']['exceptionDetails'])
            if event.get('id') == sequence:
                assert 'error' not in event, event
                return event['result']

    def evaluate(expression):
        result = call('Runtime.evaluate', expression=expression, returnByValue=True, awaitPromise=True)
        assert 'exceptionDetails' not in result, result
        return result['result'].get('value')

    def resize(width, height, mobile):
        call('Emulation.setDeviceMetricsOverride', width=width, height=height,
             deviceScaleFactor=1, mobile=mobile)

    def settle():
        evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')

    def open_atlas():
        call('Page.navigate', url=(ROOT / 'index.html').as_uri())
        for _ in range(100):
            if evaluate("document.readyState === 'complete' && Boolean(document.querySelector('#place-card h3'))"):
                break
            time.sleep(.06)
        settle()

    call('Page.enable')
    call('Runtime.enable')
    resize(1440, 1100, False)
    open_atlas()
    assert evaluate('document.querySelector(".hero-image img").naturalWidth') > 900
    assert evaluate('document.fonts.ready.then(() => document.fonts.check("800 32px Manrope", "Гольяново"))')
    assert evaluate('document.querySelectorAll(".map-marker:not([hidden])").length') == 23
    assert evaluate('document.querySelectorAll(".zone-card").length') == 4
    assert evaluate('document.querySelector("#place-select").options.length') == 23
    assert evaluate('window.mapData.layers.water.length') >= 15
    for theme, count in [('history', 4), ('street', 12), ('anchor', 7), ('all', 23)]:
        evaluate(f'document.querySelector("[data-filter={theme}]").click()')
        settle()
        assert evaluate('document.querySelector("#place-select").length') == count
    evaluate('document.querySelector(".map-marker.anchor").click()')
    assert evaluate('document.querySelector("#place-select").value') == 'pond'
    photo_ids = evaluate('window.atlas.places.filter(place => place.photo).map(place => place.id)')
    assert {'pond', 'terminal', 'church', 'babaevka', 'castle', 'cyclone'} <= set(photo_ids)
    for place_id in photo_ids:
        evaluate(f'''(() => {{
            const picker = document.querySelector('#place-select');
            picker.value = {json.dumps(place_id)};
            picker.dispatchEvent(new Event('change'));
        }})()''')
        assert evaluate('''(() => {
            const image = document.querySelector('.place-photo img');
            image.loading = 'eager';
            return image.decode().then(() => image.naturalWidth >= 600 && Boolean(image.alt));
        })()''')
        assert evaluate('document.querySelectorAll(".place-photo figcaption a").length') == 2
    evaluate('document.querySelector(".map-marker.anchor").click()')
    evaluate('document.querySelector("#next-place").click()')
    assert evaluate('document.querySelector("#place-select").value') == 'terminal'
    cyclone_marker = 'document.querySelector(\'.map-marker.anchor[aria-label="ЦНИИ «Циклон»"]\')'
    evaluate(f'{cyclone_marker}.click()')
    assert evaluate('document.querySelector("#place-select").value') == 'cyclone'
    assert evaluate('document.querySelector("#place-card h3").textContent') == 'ЦНИИ «Циклон»'
    assert 'Щёлковское шоссе, 77' in evaluate('document.querySelector(".place-address").textContent')
    assert evaluate('document.querySelectorAll("#place-card .place-source").length') == 2
    extent = evaluate('document.querySelector("#map-scale").textContent')
    evaluate('document.querySelector("[data-map-action=in]").click()')
    settle()
    closer = evaluate('document.querySelector(".map-marker").style.left')
    evaluate('document.querySelector("[data-map-action=out]").click()')
    settle()
    assert evaluate('document.querySelector(".map-marker").style.left') != closer
    assert evaluate('document.querySelector("#map-scale").textContent') == extent
    evaluate('document.querySelector("[data-map-action=reset]").click()')
    settle()
    assert evaluate('document.querySelector(".map-marker").style.left') != closer
    evaluate('document.querySelector("#show-zones").click(); document.querySelectorAll(".zone-card")[2].click()')
    settle()
    assert evaluate('document.querySelector("#show-zones").checked')
    assert evaluate('document.querySelectorAll(".zone-card[aria-pressed=true]").length') == 1
    evaluate('document.querySelector("[data-map-action=reset]").click()')
    settle()
    assert evaluate('document.querySelector("#mental-edges-note").hidden')
    canvas_image = 'document.querySelector("#cartography").toDataURL()'
    base_map = evaluate(canvas_image)
    evaluate('document.querySelector("#show-mental-edges").click()')
    settle()
    assert not evaluate('document.querySelector("#mental-edges-note").hidden')
    assert evaluate(canvas_image) != base_map
    evaluate('document.querySelector("#show-mental-edges").click()')
    settle()
    assert evaluate('document.querySelector("#mental-edges-note").hidden')
    assert evaluate(canvas_image) == base_map

    evaluate('document.querySelector("[data-filter=history]").click()')
    for place in ('castle', 'metro', 'altayskaya', 'green-moose', 'delta-view'):
        evaluate(f'document.querySelector("a[data-place={place}]").click()')
        settle()
        assert evaluate('document.querySelector("#place-select").value') == place
        assert evaluate('document.querySelector(".map-marker[aria-pressed=true]").hidden') is False
    assert evaluate('document.activeElement.matches("#place-card h3")')

    resize(390, 844, True)
    open_atlas()
    assert evaluate('document.documentElement.scrollWidth === window.innerWidth')
    assert evaluate('document.querySelector("#place-select").length') == 23
    evaluate('document.querySelector("a[data-place=kamchatskaya]").click()')
    settle()
    assert evaluate('document.querySelector("#place-card h3").textContent') == 'Камчатская улица'
    assert not evaluate('document.querySelector(".map-marker[aria-pressed=true]").hidden')
    assert evaluate('document.querySelector(".place-photo") === null')
    evaluate('document.querySelector("a[data-place=ussuriyskaya]").click()')
    assert evaluate('document.querySelector("#place-card h3").textContent') == 'Уссурийская и Хабаровская'
    evaluate('''const picker = document.querySelector('#place-select');
                picker.value = 'cyclone'; picker.dispatchEvent(new Event('change'));''')
    settle()
    assert evaluate(f'{cyclone_marker}.getAttribute("aria-pressed")') == 'true'
    assert evaluate(f'!{cyclone_marker}.hidden')
    assert evaluate('document.querySelectorAll(".map-marker:not([hidden])").length') >= 7
    assert not errors, errors
    if screenshot:
        resize(1440, 1160, False)
        open_atlas()
        metrics = call('Page.getLayoutMetrics')['cssContentSize']
        shot = call('Page.captureScreenshot', format='png', captureBeyondViewport=True,
                    clip=dict(x=0, y=0, width=1440, height=metrics['height'], scale=1))
        screenshot.write_bytes(base64.b64decode(shot['data']))
    print('Проверки Chromium пройдены: 1440 × 1100 и 390 × 844.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('chromium', help='Путь к chrome.exe или chrome-headless-shell.exe')
    parser.add_argument('--screenshot', type=Path)
    args = parser.parse_args()
    check(args.chromium, args.screenshot)
