"""wait_js(page, expr, timeout=30000, arg=None): waits until a JavaScript expression in the page is true.
Use it instead of page.wait_for_function. The app now has a content security policy (Dec 18, 2026) that blocks evaluating
strings as code, and Playwright's wait_for_function polls by doing exactly that. page.evaluate goes through the browser's
devtools channel, which the policy does not cover, so polling with it is safe."""
import time
def wait_js(page, expr, timeout=30000, arg=None):
    end = time.time() + timeout / 1000
    last = None
    while True:
        try:
            if (page.evaluate(expr, arg) if arg is not None else page.evaluate(expr)): return True
        except Exception as e:
            last = e
            if 'closed' in str(e).lower(): raise
        if time.time() > end:
            raise TimeoutError(f'wait_js timed out after {timeout} ms: {expr}' + (f' (last error: {last})' if last else ''))
        time.sleep(0.05)
