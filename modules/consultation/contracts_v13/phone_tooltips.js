// Worker-only extension of the pinned 1.3 reader. Keep the original dark
// tooltip, unboxed text and manual selection paths for screens without a light box.
((H) => {
  'use strict';
  const {phone} = H;
  const {inspect, scan} = phone;
  const overlaps = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

  // A dash can look like a fifth star at native resolution. Check the entire
  // field BEFORE choosing a panel reader. The legacy reader also repairs the
  // field, but its internal scan cannot see the light-panel detector below.
  function confirmMask(c, head, read) {
    const digits = read(c, 'eng', 4, 0, '0123456789*-');
    const plain = read(c, 'eng', 3, 1, '');
    const prefix = phone.prefix(digits.t), q = Math.max(digits.q, plain.q);
    if (!prefix || prefix !== phone.prefix(plain.t) || !Number.isFinite(q) || q < 72 ||
        !prefix.replace(/\D/g, '').startsWith(head.A.value.replace(/\D/g, ''))) return false;
    head.A = {value: prefix + '****', q, reasons: []};
    return true;
  }

  function checkField(d, head, read) {
    const value = head.A.value;
    if (phone.full(value) || phone.prefix(value)) return;
    if (confirmMask(H.crop(d, d.header.A), head, read)) return;
    // Only inset the crop when a focus outline covers the edge of the field.
    const [l,t,r,b] = d.header.A;
    const maxInset = Math.max(1, Math.round(1.5 * d.s));
    for (let k = 0; k < maxInset; k++) {
      let top = 0, bottom = 0;
      for (let x = l+k; x < r-k; x++) {
        if (d.gray[(t+k)*d.w+x] < 160) top++;
        if (d.gray[(b-k-1)*d.w+x] < 160) bottom++;
      }
      if (Math.max(top, bottom) < (r-l-2*k) * .8) return;
      const inset = k + 1;
      const c = H.crop(d, [l+inset,t+inset,r-inset,b-inset]);
      if ([4,5].includes(H.marks(c).n) && confirmMask(c, head, read)) return;
    }
  }

  // Pair dark horizontal rules around a bright, single line of text. The
  // search follows this screenshot's mobile field, never a previous customer.
  function lightPanels(d, selection) {
    const {gray, w, s} = d;
    const field = d.header.A;
    const [x0,y0,x1,y1] = phone.vicinity(d);
    const minW = Math.max(40, 62*s), maxW = 196*s;
    const minH = Math.max(11, 14*s), maxH = 46*s;
    const rules = [], panels = [];
    const side = (x,t,b) => {
      let ink = 0;
      for (let y = t+1; y < b-1; y++) if (gray[y*w+x] < 212) ink++;
      return ink >= (b-t-2)*.8;
    };
    for (let y = y0; y < y1; y++) {
      let start = x0;
      for (let x = x0; x <= x1; x++) {
        if (x !== x1 && gray[y*w+x] < 174) continue;
        const width = x - start;
        const mid = start + Math.floor(width/2);
        if (width >= minW && width <= maxW && start > x0 && x < x1 &&
            (gray[(y+1)*w+mid] > 230 || gray[(y-1)*w+mid] > 230) &&
            start < field[2] + 80*s && x > field[0] - 80*s) {
          rules.push({y, l:start, r:x});
        }
        start = x + 1;
      }
    }
    const tolerance = Math.max(1, Math.round(s));
    for (let i = 0; i < rules.length; i++) {
      const end = rules[i];
      for (let j = i - 1; j >= 0; j--) {
        const begin = rules[j], h = end.y - begin.y + 1;
        if (h > maxH) break;
        // A neighbouring glyph can touch one corner. Trim only that overhang.
        // Both side walls and the enclosed text still have to pass every check.
        const dl = Math.abs(begin.l-end.l), dr = Math.abs(begin.r-end.r);
        if (h < minH || Math.min(dl,dr) > tolerance || Math.max(dl,dr) > 6*s) continue;
        const l = dl > tolerance ? Math.max(begin.l,end.l) : Math.min(begin.l,end.l);
        const r = dr > tolerance ? Math.min(begin.r,end.r) : Math.max(begin.r,end.r);
        const t = begin.y, b = end.y+1, width = r-l;
        const panel = [l,t,r,b];
        if (width/h < 2.7 || width/h > 7 || overlaps(panel, field)) continue;
        if (panels.some(p => overlaps(p.panel, panel))) continue;
        // Resampling may leave just one pale pixel on a side of the border.
        let left = l, right = r-1;
        while (left < l+tolerance && !side(left,t,b)) left++;
        while (right >= r-tolerance && !side(right,t,b)) right--;
        if (!side(left,t,b) || !side(right,t,b)) continue;
        while (left < l+2*tolerance && side(left+1,t,b)) left++;
        while (right >= r-2*tolerance && side(right-1,t,b)) right--;
        const box = [left+1,t+1,right,b-1];
        const c = H.crop(d, box);
        if (c.blank || c.u < 1 || c.v >= c.h-1 || c.l < 1 || c.r >= c.w-1 ||
            c.r-c.l+1 < c.w*.55 || c.v-c.u+1 > c.h*.78) continue;
        if (selection && (selection[0] > box[0]+c.l || selection[1] > box[1]+c.u ||
            selection[2] <= box[0]+c.r || selection[3] <= box[1]+c.v)) continue;
        let bright = 0;
        for (const v of c.a) if (v > 230) bright++;
        if (bright < c.a.length*.65) continue;
        panels.push({panel, box, c});
        if (panels.length > 1) return panels;
      }
    }
    return panels;
  }

  function readPanel(d, base, read, selection) {
    if (!phone.prefix(base)) return null;
    const panels = lightPanels(d, selection);
    if (!panels.length) return null;
    const info = {base, field:d.header.A};
    if (panels.length > 1) return {...info, state:'ambiguous'};
    const {panel, box, c} = panels[0];
    // Keep the original greyscale. Thresholding these small glyphs can
    // close gaps in the last four digits. Never assemble a number from parts.
    const a = read(c, 'eng', 3, 1, '0123456789*-', 7);
    const b = read(c, 'eng', 4, 1, '0123456789*-', 7);
    const number = phone.full(a.t);
    if (!number || number !== phone.full(b.t) || Math.min(a.q,b.q) < 60)
      return {...info, state:'uncertain'};
    const hit = phone.resolve(base, [{number, box, panel, n:2, q:Math.max(a.q,b.q)}]);
    if (hit.state !== 'matched') return {...info, ...hit};
    if (!selection) {
      // Check for competing readings elsewhere. Do not count the same line
      // a second time with a clipped crop from the generic text detector.
      const other = scan(d, base, (cell, ...args) =>
        overlaps(cell.box, panel) ? {t:'', q:0} : read(cell, ...args));
      if (!['masked','different'].includes(other.state) && other.number !== number)
        return {...info, state:'ambiguous'};
    }
    return {...info, ...hit};
  }

  phone.scan = (d, base, read, selection) =>
    readPanel(d, base, read, selection) || scan(d, base, read, selection);
  phone.inspect = (d, head, read, hint) => {
    checkField(d, head, read);
    const result = readPanel(d, head.A.value, read);
    if (!result) return inspect(d, head, read, hint);
    if (result.state === 'matched') {
      head.A = {value:result.number, q:100, reasons:['별도 위치의 전체 번호 대조']};
      for (const key of ['C','D','F','O']) {
        if (!overlaps(d.header[key], result.panel)) continue;
        head[key].reasons.push('번호 표시가 항목을 가렸을 수 있음');
        if (key === 'F') {
          const mobile = new RegExp(result.number.split('-').join('[\\s.-]*'), 'g');
          head.F.value = head.F.value.replace(mobile, '').trim();
        }
      }
    } else {
      head.A.reasons.push(phone.notice[result.state]);
    }
    return result;
  };
})(globalThis.HWContract);
