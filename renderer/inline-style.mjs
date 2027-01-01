// Independent labels for scripts/inline_style.py, using one offline about:blank page.
import { readFileSync } from 'node:fs';
import { launch } from "./browser-runtime.mjs";

const styles = JSON.parse(readFileSync(0, 'utf8'));
process.env.CHROMIUM_PATH = process.argv[2];
const browser = await launch(30000);
try {
  const page = await browser.newPage({ offline: true });
  const labels = await page.evaluate(styles => Object.fromEntries(styles.map(css => {
    const span = document.createElement('span');
    span.textContent = '42';
    span.setAttribute('style', css);
    document.body.append(span);
    const style = getComputedStyle(span);
    const hidden = style.display === 'none' || ['hidden', 'collapse'].includes(style.visibility)
      || style.contentVisibility === 'hidden';
    const struck = style.textDecorationLine.split(' ').includes('line-through');
    return [css, hidden ? 'hidden' : struck ? 'struck' : 'active'];
  })), styles);
  console.log(JSON.stringify(labels));
} finally {
  await browser.close();
}
