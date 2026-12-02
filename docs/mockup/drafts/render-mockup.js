// Renders the .dc.html mockup files to plain HTML (no canvas runtime needed): the mockups only use
// {{dotted.paths}}, <sc-for list as> and <sc-if value>. Usage: node render.js <mockup dir> <out dir> Name...
const fs = require('fs');
const path = require('path');
const [src, out, ...names] = process.argv.slice(2);

const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const look = (scope, p) => p.trim().split('.').reduce((o, k) => (o == null ? undefined : o[k]), scope);
const sub = (text, scope) => text.replace(/\{\{([^}]*)\}\}/g, (_m, p) => { const v = look(scope, p); return v == null ? '' : esc(v); });

function expand(str, scope) {
  const re = /<(\/?)sc-(for|if)\b([^>]*)>/g;
  let out = '', last = 0, m;
  while ((m = re.exec(str))) {
    if (m[1]) continue; // a stray close tag; handled by the matching open below
    out += sub(str.slice(last, m.index), scope);
    // find the matching close
    let depth = 1, j = re.lastIndex, close = null, c;
    const scan = /<(\/?)sc-(for|if)\b[^>]*>/g;
    scan.lastIndex = j;
    while ((c = scan.exec(str))) {
      depth += c[1] ? -1 : 1;
      if (!depth) { close = c; break; }
    }
    if (!close) throw new Error('unclosed sc-' + m[2]);
    const inner = str.slice(j, close.index);
    const attr = n => { const a = new RegExp(n + '="([^"]*)"').exec(m[3]); return a ? a[1] : ''; };
    if (m[2] === 'for') {
      const list = look(scope, attr('list').replace(/[{}]/g, '')) || [];
      const as = attr('as');
      for (const item of list) out += expand(inner, { ...scope, [as]: item });
    } else if (look(scope, attr('value').replace(/[{}]/g, ''))) {
      out += expand(inner, scope);
    }
    last = scan.lastIndex;
    re.lastIndex = last;
  }
  return out + sub(str.slice(last), scope);
}

for (const name of names) {
  const text = fs.readFileSync(path.join(src, name + '.dc.html'), 'utf8').replace(/\r\n/g, '\n');
  const tpl = /<x-dc>([\s\S]*?)<\/x-dc>/.exec(text)[1];
  const helmet = (/<helmet>([\s\S]*?)<\/helmet>/.exec(tpl) || [0, ''])[1];
  const body = tpl.replace(/<helmet>[\s\S]*?<\/helmet>/, '');
  const code = /<script type="text\/x-dc"[^>]*>([\s\S]*?)<\/script>/.exec(text)[1];
  const props = JSON.parse((/data-props='([^']*)'/.exec(text) || [0, '{}'])[1]);
  const Component = new Function('DCLogic', code + '; return Component;')(class DCLogic { constructor() { this.props = {}; } });
  const vals = new Component().renderVals();
  const html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>' + name + '</title>' + helmet +
    '</head><body>' + expand(body, vals) + '</body></html>';
  fs.writeFileSync(path.join(out, name + '.html'), html);
  console.log(name, JSON.stringify((props.$preview) || {}));
}
