#!/usr/bin/env python3
"""Check the static product page. Use AXE_PATH to enable the local axe audit."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('X0R_QA_URL', 'https://x0r-labs.github.io/site/')
OUT = Path(os.environ.get('QA_OUT', '/tmp/x0r-product-qa'))
AXE = os.environ.get('AXE_PATH')
CORE = 'https://github.com/X0R-labs/core/blob/51a120e10c8871e26504b5065c4479436a9bb7d8/'
WIDTHS = (320, 375, 390, 430, 768, 1280)
GEOMETRY = '''() => {
  const overflow = [...document.querySelectorAll('main *,header *,footer *')]
    .filter(e => !e.closest('svg') || e.matches('svg'))
    .filter(e => e.getBoundingClientRect().width)
    .filter(e => { const r = e.getBoundingClientRect(); return r.left < -1 || r.right > innerWidth + 1; })
    .map(e => e.tagName + '.' + e.className);
  const ids = Array.from(document.querySelectorAll('[id]'), e => e.id);
  return {
    width: innerWidth, documentWidth: document.documentElement.scrollWidth, overflow,
    duplicateIds: ids.length - new Set(ids).size,
    missingTargets: [...document.querySelectorAll('a[href^="#"],[aria-controls],[aria-labelledby]')]
      .flatMap(e => (e.hash || e.getAttribute('aria-controls') || e.getAttribute('aria-labelledby')).replace(/^#/, '').split(' '))
      .filter(id => !document.getElementById(id)),
    unloadedImages: [...document.images].filter(i => !i.complete || !i.naturalWidth).length,
  };
}'''


def check_geometry(page, width):
    geometry = page.evaluate(GEOMETRY)
    assert geometry == dict(width=width, documentWidth=width, overflow=[], duplicateIds=0,
                            missingTargets=[], unloadedImages=0), geometry


def check_samples(page):
    assert page.locator('#story-sequence li:visible').count() == 4
    assert page.locator('.product-chain li:visible').count() == 4
    expect(page.locator('.chain-verdict')).to_contain_text('Verification failed at row 2')
    tables = page.get_by_role('table')
    assert tables.count() == 2
    assert tables.nth(0).locator('td').all_text_contents() == ['1', '0', '1', '0']
    assert tables.nth(1).locator('td').all_text_contents() == ['2', '2']
    assert page.locator('#operator .product-steps li > strong:last-child').all_text_contents() == [
        '0 handler entries', '1 handler entry',
    ]
    expect(page.locator('#litellm .product-path')).to_contain_text('HTTP 403')
    expect(page.locator('#mcp .product-path')).to_contain_text('Ownership rules deny calls without a token.')


def check_width(browser, width):
    context = browser.new_context(viewport={'width': width, 'height': 900},
                                  is_mobile=width <= 430, has_touch=width <= 430,
                                  device_scale_factor=1)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    assert page.goto(BASE + 'product.html').status == 200
    check_geometry(page, width)
    check_samples(page)
    assert page.locator('h1').count() == 1
    assert page.locator('form').count() == 0
    assert page.locator('link[rel=canonical]').get_attribute('href') == 'https://x0r-labs.github.io/site/product.html'
    assert page.evaluate('performance.getEntriesByType("resource").every(e => new URL(e.name).origin === location.origin)')
    sources = page.locator('a[href^="https:"]')
    assert sources.count() > 0 and all(link.get_attribute('href').startswith(CORE) for link in sources.all())
    for asset in ('favicon.svg', 'styles.css', 'product.css', 'product.js', 'social-preview.png'):
        assert context.request.get(BASE + asset).status == 200, asset

    page.keyboard.press('Tab')
    expect(page.get_by_role('link', name='Skip to content')).to_be_focused()
    page.keyboard.press('Enter')
    expect(page.locator('#main')).to_be_focused()
    play = page.get_by_role('button', name='Play calls')
    play.focus()
    page.keyboard.press('Space')
    expect(page.get_by_role('button', name='Replay calls')).to_be_focused()
    assert page.locator('#story-sequence').evaluate('e => e.classList.contains("is-running")')
    assert page.locator('button:visible').evaluate_all('buttons => buttons.every(e => e.getBoundingClientRect().height >= 44)')

    if width in (320, 390, 1280):
        page.evaluate('scrollTo({top:0,behavior:"instant"})')
        page.screenshot(path=OUT / f'product-hero-{width}.png', animations='disabled')
        page.screenshot(path=OUT / f'product-{width}.png', full_page=True, animations='disabled',
                        style='.site-header{position:relative!important}')
    audit = None
    if AXE:
        page.add_script_tag(path=AXE)
        audit = page.evaluate('''async () => {
          const r = await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22a','wcag22aa']}});
          return {violations:r.violations.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)})),
            incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)})),passes:r.passes.length};
        }''')
        assert not audit['violations'], audit
    assert not errors, errors
    context.close()
    print(f'PASS product at {width}px: layout, assets, anchors, samples, keyboard, console', flush=True)
    return {'width': width, 'axe': audit, 'consoleErrors': errors}


def check_navigation(browser):
    page = browser.new_page(viewport={'width': 390, 'height': 900})
    assert page.goto(BASE).status == 200
    expect(page.get_by_role('navigation', name='Footer').locator('a[href="product.html"]')).to_be_visible()
    page.get_by_role('button', name='Toggle menu').click()
    page.get_by_role('navigation', name='Main').get_by_role('link', name='X0R Core').click()
    expect(page).to_have_url(BASE + 'product.html')
    assert page.goto(BASE + 'investors.html').status == 200
    page.get_by_role('navigation', name='Footer').get_by_role('link', name='X0R Core').click()
    expect(page).to_have_url(BASE + 'product.html')
    page.close()


def check_motion(browser):
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    page.goto(BASE + 'product.html')
    page.wait_for_selector('.product-flow .product-sequence.is-visible.is-running')
    story = page.locator('#story-sequence')
    first = story.locator('li').first
    play = page.get_by_role('button', name='Play calls')
    play.scroll_into_view_if_needed()
    play.click()
    page.wait_for_function('document.querySelector("#story-sequence").classList.contains("is-visible")')
    assert first.evaluate('e => getComputedStyle(e).animationPlayState') == 'running'
    pause = page.get_by_role('button', name='Pause motion')
    pause.focus()
    page.keyboard.press('Enter')
    expect(page.get_by_role('button', name='Resume motion')).to_be_focused()
    assert first.evaluate('e => getComputedStyle(e).animationPlayState') == 'paused'
    page.keyboard.press('Enter')
    assert first.evaluate('e => getComputedStyle(e).animationPlayState') == 'running'

    # Exercise the visibilitychange listener without relying on an OS tab switch.
    page.evaluate('''Object.defineProperty(document, 'hidden', {configurable:true,value:true});
      document.dispatchEvent(new Event('visibilitychange'));''')
    assert first.evaluate('e => getComputedStyle(e).animationPlayState') == 'paused'
    page.evaluate('''delete document.hidden;
      document.dispatchEvent(new Event('visibilitychange'));''')
    assert first.evaluate('e => getComputedStyle(e).animationPlayState') == 'running'

    page.evaluate('scrollTo({top:0,behavior:"instant"})')
    page.wait_for_function('!document.querySelector("#story-sequence").classList.contains("is-visible")')
    assert first.evaluate('e => getComputedStyle(e).animationPlayState') == 'paused'
    page.get_by_role('button', name='Replay calls').click()
    page.wait_for_function('''() => {
      const cue = document.querySelector('#story-sequence .product-cue:last-child');
      return cue.getAnimations().length === 0 && cue.closest('.is-running');
    }''')
    assert first.evaluate('e => getComputedStyle(e).animationIterationCount') == '1'
    tamper = page.get_by_role('button', name='Play tamper check')
    tamper.click()
    expect(page.get_by_role('button', name='Replay tamper check')).to_be_visible()
    assert page.locator('.chain-edited').evaluate('e => getComputedStyle(e).animationName') == 'product-cue, product-edit'
    page.emulate_media(reduced_motion='reduce')
    assert page.locator('#motion-toggle').is_hidden()
    assert tamper.is_hidden()
    assert page.locator('.product-cue').evaluate_all('es => es.every(e => getComputedStyle(e).animationName === "none")')
    check_samples(page)
    page.close()


def check_fallback(browser, **options):
    page = browser.new_page(viewport={'width': 320, 'height': 900}, **options)
    page.goto(BASE + 'product.html')
    check_geometry(page, 320)
    check_samples(page)
    assert page.locator('#motion-toggle').is_hidden()
    assert page.locator('[data-replay-label]:visible').count() == 0
    assert page.locator('.product-cue').evaluate_all('es => es.every(e => getComputedStyle(e).animationName === "none")')
    expect(page.get_by_role('link', name='Story demo guide')).to_be_visible()
    if options.get('java_script_enabled') is False:
        expect(page.locator('.product-noscript')).to_be_visible()
    page.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        reports = [check_width(browser, width) for width in WIDTHS]
        check_navigation(browser)
        check_motion(browser)
        check_fallback(browser, java_script_enabled=False)
        check_fallback(browser, reduced_motion='reduce')
        browser.close()
    (OUT / 'product-results.json').write_text(json.dumps({
        'responsive': reports, 'navigation': 'passed', 'motion': 'passed',
        'noJavaScript': 'passed', 'reducedMotion': 'passed',
    }, indent=2) + '\n')
    print('PASS: product navigation, finite playback, global/offscreen/hidden-tab pause and static fallbacks', flush=True)


if __name__ == '__main__':
    main()
