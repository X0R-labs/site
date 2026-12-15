#!/usr/bin/env python3
"""Check the static product page. Use AXE_PATH to enable the local axe audit."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('X0R_QA_URL', 'https://x0r-labs.github.io/site/')
OUT = Path(os.environ.get('QA_OUT', '/tmp/x0r-product-qa'))
AXE = os.environ.get('AXE_PATH')
MOTION_SHOTS = os.environ.get('QA_MOTION_SHOTS')
CORE = 'https://github.com/X0R-labs/core/blob/bd2e495766c0ecb77ce0d52de4090549f2e0bf2f/'
WIDTHS = (320, 375, 390, 430, 700, 701, 768, 960, 1280)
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


# Use representative names to catch missing cues, then check every registered animation.
MOTION_GROUPS = (
    ('#hero-sequence', '#hero-sequence', None, {
        'draw-line', 'request-check', 'policy-scan', 'request-park', 'hero-stop',
        'request-shake', 'denied-record', 'request-travel', 'slide-in', 'stamp-in',
    }),
    ('#features', '#features-title, .product-feature', None, {'reveal-up'}),
    ('#cases-title', '#cases-title', None, {'reveal-up'}),
    ('#story-sequence', '#story-sequence', 'Play calls', {
        'slide-in', 'stamp-in', 'handler-run', 'draw-line', 'reveal-in',
    }),
    ('.product-charts', '#runs-chart, #split-chart', None, {
        'bar-grow', 'reveal-in', 'count-hide', 'count-show', 'split-sweep', 'split-label',
    }),
    ('#tamper-sequence', '#tamper-sequence', 'Play tamper check', {
        'link-verified', 'chain-verify', 'chain-stop', 'tamper-edit',
        'count-hide', 'count-show', 'slide-in',
    }),
    ('.product-deployment-grid', '#litellm-sequence, #mcp-sequence', None, {
        'draw-line', 'request-park', 'request-travel', 'gateway-rebound',
        'proxy-stop', 'stamp-in',
    }),
    ('#deployment-title', '#deployment-title', None, {'reveal-up'}),
    ('#try-title', '#try-title', None, {'reveal-up'}),
)


def watch_errors(page):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    return errors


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
    expect(page.locator('#mcp .product-path')).to_contain_text('Caller token missing.')


def check_width(browser, width):
    context = browser.new_context(viewport={'width': width, 'height': 900},
                                  is_mobile=width <= 430, has_touch=width <= 430,
                                  device_scale_factor=1)
    page = context.new_page()
    errors = watch_errors(page)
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
        # Check contrast on settled states, not on text mid-fade.
        page.evaluate('document.getAnimations().forEach(a => a.finish())')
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


def scroll_to(page, selector):
    page.locator(selector).evaluate('e => e.scrollIntoView({block:"center", behavior:"instant"})')


def check_pause(page, state, *, include_finished=False, allow_done=False):
    # allow_done: after resuming, short animations may already have finished.
    page.wait_for_function("""([state, includeFinished, allowDone]) => {
      const animations = window.motionAnimations.filter(a => includeFinished || a.playState !== 'finished');
      return (animations.length || allowDone) && animations.every(a => a.playState === state && !a.pending &&
        getComputedStyle(a.effect.target).animationPlayState.split(', ').every(value => value === state));
    }""", arg=[state, include_finished, allow_done], timeout=2_000)


def wait_for_finish(page):
    page.wait_for_function(
        'window.motionAnimations.every(animation => animation.playState === "finished")',
        timeout=6_000,
    )


def check_motion(browser, group, *, intersection_observer=True):
    target, selectors, play_label, names = group
    page = browser.new_page(viewport={'width': 1280, 'height': 900}, reduced_motion='no-preference')
    errors = watch_errors(page)
    if not intersection_observer:
        page.add_init_script('delete window.IntersectionObserver')
    assert page.goto(BASE + 'product.html').status == 200
    if target != '#hero-sequence':
        scroll_to(page, target)
    if play_label:
        page.get_by_role('button', name=play_label).click()
    page.wait_for_function("""selector => {
      const sequences = [...document.querySelectorAll(selector)];
      return sequences.length && sequences.every(e => e.matches('.is-visible.is-running'));
    }""", arg=selectors, timeout=2_000)
    animations = page.evaluate("""selector => {
      window.motionAnimations = [...document.querySelectorAll(selector)]
        .flatMap(e => e.getAnimations({subtree: true}));
      return window.motionAnimations.map(a => [a.animationName, a.effect.getComputedTiming().endTime]);
    }""", selectors)
    assert names <= {name for name, _ in animations}, animations
    assert all(0 < end <= 6_000 for _, end in animations), animations
    check_pause(page, 'running')

    # Exercise the keyboard control without moving the diagrams out of view.
    page.locator('#motion-toggle').evaluate('e => e.focus({preventScroll: true})')
    page.keyboard.press('Enter')
    expect(page.get_by_role('button', name='Resume motion')).to_be_focused()
    check_pause(page, 'paused')
    elapsed = page.evaluate('window.motionAnimations.map(a => a.currentTime)')
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
    assert page.evaluate('window.motionAnimations.map(a => a.currentTime)') == elapsed
    page.keyboard.press('Enter')
    check_pause(page, 'running', allow_done=True)

    # Dispatch the same event as a tab switch, without relying on OS focus.
    if target in ('#hero-sequence', '#story-sequence'):
        page.evaluate("""Object.defineProperty(document, 'hidden', {configurable:true,value:true});
          document.dispatchEvent(new Event('visibilitychange'));""")
        check_pause(page, 'paused')
        page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
        check_pause(page, 'running', allow_done=True)
        offscreen = 'document.body.scrollHeight' if target == '#hero-sequence' else '0'
        page.evaluate(f'scrollTo({{top:{offscreen},behavior:"instant"}})')
        check_pause(page, 'paused')
        scroll_to(page, target)
        check_pause(page, 'running', allow_done=True)

    wait_for_finish(page)
    if play_label:
        replay = page.get_by_role('button', name=play_label.replace('Play', 'Replay', 1))
        replay.click()
        check_pause(page, 'running', include_finished=True)
        # Replay rewinds the same timeline, including both passes of the tamper pulse.
        assert page.evaluate('window.motionAnimations.every(a => a.currentTime < 600)')
        wait_for_finish(page)
    assert not errors, errors
    page.close()
    print(f'PASS motion {target}: finite playback and pause', flush=True)


def check_final_visuals(page):
    for selector in ('.route-seal', '.story-verdict', '.chart-final', '.chain-after',
                     '.chain-crack', '.chain-verdict', '.route-refusal strong',
                     '.product-heading', '.product-feature'):
        assert page.locator(selector).evaluate_all(
            'elements => elements.length && elements.every(e => getComputedStyle(e).opacity === "1")'
        ), selector
    for selector in ('.route-packet', '.chart-initial', '.chart-middle', '.chain-before', '.chain-track i'):
        assert page.locator(selector).evaluate_all(
            'elements => elements.length && elements.every(e => getComputedStyle(e).opacity === "0")'
        ), selector
    assert page.locator('.chart-final').all_text_contents() == ['1', '1', '2', '2']
    assert page.locator('.chart-bar').evaluate_all(
        'elements => elements.every(e => getComputedStyle(e).transform === "none")'
    )
    assert page.evaluate('document.getAnimations().length === 0')


def check_preference_change(browser):
    page = browser.new_page(viewport={'width': 1280, 'height': 900}, reduced_motion='no-preference')
    errors = watch_errors(page)
    assert page.goto(BASE + 'product.html').status == 200
    running = page.locator('#hero-sequence.is-running')
    expect(running).to_be_visible()
    page.emulate_media(reduced_motion='reduce')
    expect(page.locator('#motion-toggle')).to_be_hidden()
    expect(running).to_have_count(0)
    check_final_visuals(page)
    page.emulate_media(reduced_motion='no-preference')
    expect(page.locator('#motion-toggle')).to_be_visible()
    expect(running).to_be_visible()
    assert not errors, errors
    page.close()


def capture_motion(browser, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for width in (1280, 390):
        page = browser.new_page(viewport={'width': width, 'height': 900},
                                device_scale_factor=1, reduced_motion='no-preference')
        page.goto(BASE + 'product.html')
        for target, label, frame, play in (
            ('#hero-sequence', 'hero-split', 2290, None),
            ('#tamper-sequence', 'tamper-recheck', 3570, 'Play tamper check'),
        ):
            scroll_to(page, target)
            if play:
                page.get_by_role('button', name=play).click()
            page.wait_for_function(
                'selector => document.querySelector(selector).matches(".is-visible.is-running")',
                arg=target,
            )
            page.locator(target).evaluate("""(sequence, frame) => {
              sequence.getAnimations({subtree: true}).forEach(animation => {
                animation.pause();
                animation.currentTime = frame;
              });
            }""", frame)
            page.screenshot(path=folder / f'{label}-{width}.png')
        page.close()


def check_fallback(browser, **options):
    page = browser.new_page(viewport={'width': 320, 'height': 900}, **options)
    errors = watch_errors(page)
    assert page.goto(BASE + 'product.html').status == 200
    check_geometry(page, 320)
    check_samples(page)
    expect(page.locator('#motion-toggle')).to_be_hidden()
    assert page.locator('[data-replay-label]:visible').count() == 0
    check_final_visuals(page)
    expect(page.get_by_role('link', name='Story demo guide')).to_be_visible()
    if options.get('java_script_enabled') is False:
        expect(page.locator('.product-noscript')).to_be_visible()
    assert not errors, errors
    page.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        reports = [check_width(browser, width) for width in WIDTHS]
        check_navigation(browser)
        for group in MOTION_GROUPS:
            check_motion(browser, group)
        check_motion(browser, MOTION_GROUPS[0], intersection_observer=False)
        check_preference_change(browser)
        check_fallback(browser, java_script_enabled=False)
        check_fallback(browser, reduced_motion='reduce')
        if MOTION_SHOTS:
            capture_motion(browser, Path(MOTION_SHOTS))
        browser.close()
    (OUT / 'product-results.json').write_text(json.dumps({
        'responsive': reports, 'navigation': 'passed', 'motion': 'passed',
        'noJavaScript': 'passed', 'reducedMotion': 'passed',
    }, indent=2) + '\n')
    print('PASS: product navigation, finite playback, global/offscreen/hidden-tab pause and static fallbacks', flush=True)


if __name__ == '__main__':
    main()
