/* สร้างไฟล์ Word (.docx จริง) ของตารางเรียน/ตารางสอนในเบราว์เซอร์ — ไม่ต้องติดตั้งอะไรเพิ่มบนเซิร์ฟเวอร์
 * ใช้ HTML จาก pageHTML() ชุดเดียวกับปุ่มพิมพ์ → แปลงเป็น OOXML (ตาราง รวมช่อง ข้อความแนวตั้ง เส้นทแยง) แล้วบีบเป็น zip
 * ttDocx.download(pageHtmlList, filename) */
(function () {
  const FONT = 'TH SarabunPSK';
  const xe = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const TH = /[฀-๿]/;

  // ---------- run / paragraph ----------
  function run(t, o) {
    o = o || {};
    const sz = Math.round((o.sz || 14) * 2);
    // แยกไทย/ไม่ใช่ไทย ใส่ w:cs ให้ Word ตัดคำไทยถูก
    return (String(t).match(/[฀-๿]+|[^฀-๿]+/g) || ['']).map(part =>
      `<w:r><w:rPr><w:rFonts w:ascii="${FONT}" w:hAnsi="${FONT}" w:cs="${FONT}" w:eastAsia="${FONT}"/>${o.b ? '<w:b/><w:bCs/>' : ''}<w:noProof/>` +
      `<w:sz w:val="${sz}"/><w:szCs w:val="${sz}"/>${TH.test(part) ? '<w:cs/>' : ''}<w:lang w:val="th-TH" w:eastAsia="th-TH" w:bidi="th-TH"/></w:rPr>` +
      `<w:t xml:space="preserve">${xe(part)}</w:t></w:r>`).join('');
  }
  function para(runs, o) {
    o = o || {};
    const jc = o.jc || 'center';
    const line = o.line ? `<w:spacing w:before="0" w:after="0" w:line="${o.line}" w:lineRule="auto"/>` : '<w:spacing w:before="0" w:after="0"/>';
    return `<w:p><w:pPr>${o.keep ? '<w:keepNext/>' : ''}${line}<w:jc w:val="${jc}"/></w:pPr>${runs}</w:p>`;
  }
  const pageBreak = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>';

  // ---------- เซลล์จาก HTML ของ pageHTML ----------
  function cellParas(td, rowIdx) {
    const cl = td.classList;
    if (cl.contains('rot')) return [para(run(td.textContent.trim(), { sz: 13 }))];
    if (cl.contains('diag')) return [para(run('เวลา', { sz: 13, b: true }), { jc: 'right', line: 200 }), para(run('วัน', { sz: 13, b: true }), { jc: 'left', line: 200 })];
    if (cl.contains('dayname')) return [para(run(td.textContent.trim(), { sz: 15, b: true }))];
    if (cl.contains('tt-cell')) {
      const multi = cl.contains('multi'), out = [];
      [...td.children].forEach(x => {
        if (x.classList.contains('ml')) {
          const b = x.querySelector('b'), tk = x.querySelector('.tk');
          const tkt = tk ? tk.textContent.replace(/,/g, ', ') : '';
          out.push(para(run(b ? b.textContent : '', { b: true, sz: 12.5 }) + (tk ? run(' ' + tkt, { sz: tkt.length > 14 ? 10.5 : 11.5 }) : ''), { line: 210 }));
        } else {
          const t = x.textContent.trim(), ln1 = x.classList.contains('ln1');
          const sz = ln1 ? (t.length > 16 ? 13 : 14) : (t.length > 12 ? 12 : 14);
          out.push(para(run(ln1 ? t : t.replace(/,/g, ', '), { b: ln1, sz }), { line: multi ? 210 : 240 }));
        }
      });
      return out.length ? out : [para('')];
    }
    const t = td.textContent.trim();
    return [para(run(t, { b: td.tagName === 'TH', sz: rowIdx === 0 ? 14 : 12.5 }))];
  }

  // แปลงตาราง HTML (มี colspan/rowspan) → แถวของ OOXML โดยไล่ตำแหน่งคอลัมน์จริงในกริด
  function tableXml(tbl, colsPt) {
    const grid = colsPt.map(w => `<w:gridCol w:w="${Math.round(w * 20)}"/>`).join('');
    const trs = [...tbl.querySelectorAll('tr')];
    const pending = {};            // col → {left: แถวที่เหลือ, span}
    let rowsXml = '';
    trs.forEach((tr, ri) => {
      const cells = [...tr.children];
      let col = 0, xml = '', ci = 0;
      const isDay = tr.classList.contains('day');
      while (col < colsPt.length) {
        if (pending[col] && pending[col].left > 0) {     // ช่องที่ถูก rowspan จากแถวบนครอบ
          const p = pending[col]; p.left--;
          xml += tc(colsPt, col, p.span, '<w:vMerge/>', p.rot ? '<w:textDirection w:val="btLr"/>' : '', para(''));
          col += p.span; continue;
        }
        const td = cells[ci++];
        if (!td) break;
        const cs = +td.getAttribute('colspan') || 1, rs = +td.getAttribute('rowspan') || 1;
        const rot = td.classList.contains('rot');
        let extra = rot ? '<w:textDirection w:val="btLr"/>' : '';
        if (td.classList.contains('diag')) extra += '<w:tcBorders><w:tr2bl w:val="single" w:sz="6" w:space="0" w:color="000000"/></w:tcBorders>';
        if (rs > 1) pending[col] = { left: rs - 1, span: cs, rot };
        xml += tc(colsPt, col, cs, rs > 1 ? '<w:vMerge w:val="restart"/>' : '', extra, cellParas(td, ri).join(''));
        col += cs;
      }
      const h = isDay ? 1080 : 380;
      rowsXml += `<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="${h}" w:hRule="atLeast"/></w:trPr>${xml}</w:tr>`;
    });
    const bd = s => `<w:${s} w:val="single" w:sz="6" w:space="0" w:color="000000"/>`;
    return `<w:tbl><w:tblPr><w:tblW w:w="${Math.round(colsPt.reduce((a, b) => a + b, 0) * 20)}" w:type="dxa"/><w:jc w:val="center"/>` +
      `<w:tblBorders>${['top', 'left', 'bottom', 'right', 'insideH', 'insideV'].map(bd).join('')}</w:tblBorders>` +
      `<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="40" w:type="dxa"/><w:right w:w="40" w:type="dxa"/></w:tblCellMar></w:tblPr>` +
      `<w:tblGrid>${grid}</w:tblGrid>${rowsXml}</w:tbl>`;
  }
  function tc(colsPt, col, span, vm, extra, content) {
    const w = colsPt.slice(col, col + span).reduce((a, b) => a + b, 0);
    return `<w:tc><w:tcPr><w:tcW w:w="${Math.round(w * 20)}" w:type="dxa"/>${span > 1 ? `<w:gridSpan w:val="${span}"/>` : ''}${vm}` +
      `${extra.includes('tcBorders') ? extra.match(/<w:tcBorders>.*<\/w:tcBorders>/)[0] : ''}${extra.includes('textDirection') ? '<w:textDirection w:val="btLr"/>' : ''}<w:vAlign w:val="center"/></w:tcPr>${content}</w:tc>`;
  }
  // ตารางไม่มีเส้น (หัวเรื่อง + กล่องจำนวนคาบ / ช่องลงนาม)
  function plainTable(colsPt, cellsXml, boxCol) {
    const nb = s => `<w:${s} w:val="nil"/>`;
    const tcs = cellsXml.map((c, i) => {
      const box = i === boxCol ? `<w:tcBorders>${['top', 'left', 'bottom', 'right'].map(s => `<w:${s} w:val="single" w:sz="6" w:space="0" w:color="000000"/>`).join('')}</w:tcBorders>` : '';
      const mar = i === boxCol ? '<w:tcMar><w:left w:w="100" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tcMar>' : '';
      return `<w:tc><w:tcPr><w:tcW w:w="${Math.round(colsPt[i] * 20)}" w:type="dxa"/>${box}${mar}<w:vAlign w:val="${i === boxCol ? 'top' : 'bottom'}"/></w:tcPr>${c}</w:tc>`;
    }).join('');
    return `<w:tbl><w:tblPr><w:tblW w:w="${Math.round(colsPt.reduce((a, b) => a + b, 0) * 20)}" w:type="dxa"/><w:jc w:val="center"/>` +
      `<w:tblBorders>${['top', 'left', 'bottom', 'right', 'insideH', 'insideV'].map(nb).join('')}</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr>` +
      `<w:tblGrid>${colsPt.map(w => `<w:gridCol w:w="${Math.round(w * 20)}"/>`).join('')}</w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>${tcs}</w:tr></w:tbl>`;
  }

  function pageXml(html) {
    const box = document.createElement('div');
    box.innerHTML = html;
    const title = box.querySelector('.tt-title').textContent.trim();
    const cnt = box.querySelector('.tt-box');
    const cntLines = cnt ? cnt.innerHTML.split(/<br\s*\/?>/i).map(x => x.replace(/<[^>]+>/g, '').trim()).filter(Boolean) : [];
    const grid = box.querySelector('table.tt-grid');
    const cols = [...grid.querySelectorAll('col')].map(c => parseFloat(c.style.width) || 60);
    const total = cols.reduce((a, b) => a + b, 0);
    let x = '';
    if (cntLines.length) {
      x += plainTable([total - 110, 110], [para(run(title, { b: true, sz: 17 })), cntLines.map(l => para(run(l, { sz: 12 }), { jc: 'left', line: 190 })).join('')], 1);
    } else {
      x += para(run(title, { b: true, sz: 18 }), { keep: true });
    }
    x += para(run(' ', { sz: 3 }), { line: 120 });
    x += tableXml(grid, cols);
    x += para(run(' ', { sz: 6 }), { keep: true, line: 160 });
    const signs = [...box.querySelectorAll('.tt-sign')].map(sg => sg.innerHTML.replace(/<img[^>]*>/g, '').split(/<br\s*\/?>/i).map(s => s.replace(/<[^>]+>/g, '').trim()));
    if (signs.length) {
      const w = total / signs.length;
      x += plainTable(signs.map(() => w), signs.map(ls => ls.map((l, i) => para(run(i === 0 ? 'ลงชื่อ' + '.'.repeat(38) : l, { sz: 14 }), { line: 220 })).join('')), -1);
    }
    return x;
  }

  function documentXml(pages) {
    const body = pages.map((h, i) => (i ? pageBreak : '') + pageXml(h)).join('');
    // A4 แนวนอน 16838 x 11906 twips · ขอบ ซ้าย/ขวา 0.5" บน 0.45" ล่าง 0.35"
    return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>${body}` +
      `<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="560" w:right="720" w:bottom="400" w:left="720" w:header="280" w:footer="280" w:gutter="0"/></w:sectPr></w:body></w:document>`;
  }
  const STYLES = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="${FONT}" w:hAnsi="${FONT}" w:cs="${FONT}" w:eastAsia="${FONT}"/><w:sz w:val="28"/><w:szCs w:val="28"/><w:lang w:val="th-TH" w:eastAsia="th-TH" w:bidi="th-TH"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>`;
  const CT = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>`;
  const RELS = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>`;
  const DOCRELS = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`;

  // ---------- zip (store, ไม่บีบอัด) ----------
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  function crc32(b) { let c = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
  function zip(files) {
    const enc = new TextEncoder(), parts = [], central = [];
    let off = 0;
    const u16 = v => [v & 0xFF, (v >>> 8) & 0xFF], u32 = v => [v & 0xFF, (v >>> 8) & 0xFF, (v >>> 16) & 0xFF, (v >>> 24) & 0xFF];
    files.forEach(([name, text]) => {
      const nb = enc.encode(name), data = enc.encode(text), crc = crc32(data);
      const head = new Uint8Array([...u32(0x04034b50), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(0), ...u16(0x21),
        ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(nb.length), ...u16(0)]);
      parts.push(head, nb, data);
      central.push(new Uint8Array([...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(0), ...u16(0x21),
        ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(nb.length), ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(0), ...u32(off)]), nb);
      off += head.length + nb.length + data.length;
    });
    const cdSize = central.reduce((a, b) => a + b.length, 0);
    const end = new Uint8Array([...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(files.length), ...u16(files.length), ...u32(cdSize), ...u32(off), ...u16(0)]);
    return new Blob([...parts, ...central, end], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
  }

  function build(pages) {
    return zip([['[Content_Types].xml', CT], ['_rels/.rels', RELS], ['word/_rels/document.xml.rels', DOCRELS],
      ['word/styles.xml', STYLES], ['word/document.xml', documentXml(pages)]]);
  }
  function download(pages, filename) {
    const blob = build(pages);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    return blob;
  }
  window.ttDocx = { build, download };
})();
