"""Validate built PDFs and render canonical pages for release inspection.

Requires PyMuPDF and Pillow in Python; DOCS_PYTHON_LIBS can point to a local
dependency directory. All generated images stay in ignored docs/.build.
"""
from pathlib import Path
import os, sys, json, hashlib, subprocess, re

ROOT = Path(__file__).resolve().parents[1]
local_libs = Path(os.environ.get('DOCS_PYTHON_LIBS', ROOT.parent / '.tools/python'))
if local_libs.exists():
    sys.path.insert(0, str(local_libs))
import pymupdf
from PIL import Image, ImageDraw

jobs_path = ROOT / 'docs/.build/integration-jobs.json'
if not jobs_path.exists():
    jobs_path = ROOT / 'docs/.build/documents.json'
report = json.loads(jobs_path.read_text(encoding='utf-8'))
if '--canonical-only' in sys.argv:
    report = [entry for entry in report if entry['pdf'].startswith('docs')]
out = ROOT / 'docs/.build/integration-review'
out.mkdir(parents=True, exist_ok=True)
results = []
for entry in report:
    path = ROOT / entry['pdf']
    doc = pymupdf.open(path)
    errors = []
    texts = []
    for index, page in enumerate(doc):
        text = page.get_text()
        texts.append(text)
        if '\ufffd' in text or '@@' in text:
            errors.append({'page': index + 1, 'reason': 'replacement or template marker'})
        for block in page.get_text('blocks'):
            if block[0] < -1 or block[1] < -1 or block[2] > page.rect.width + 1 or block[3] > page.rect.height + 1:
                errors.append({'page': index + 1, 'reason': 'out of page', 'bbox': block[:4], 'text': block[4][:100]})
    item = {'id': entry['id'], 'pdf': path.relative_to(ROOT).as_posix(), 'pages': len(doc), 'issues': errors,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    if path.is_relative_to(ROOT / 'docs'):
        label = entry['id'].replace('.', '-')
        for index, page in enumerate(doc):
            page.get_pixmap(matrix=pymupdf.Matrix(1, 1)).save(out / f'{label}-{index+1:03}.png')
        sheets = []
        for start in range(0, len(doc), 9):
            sheet = Image.new('RGB', (1260, 1830), '#d9dde0')
            draw = ImageDraw.Draw(sheet)
            for offset in range(min(9, len(doc) - start)):
                im = Image.open(out / f'{label}-{start+offset+1:03}.png')
                im.thumbnail((400, 570))
                x, y = offset % 3 * 420 + 10, offset // 3 * 610 + 25
                sheet.paste(im, (x, y))
                draw.text((x, y-18), f'{entry["id"]} / page {start+offset+1}', fill='black')
            filename = f'{label}-sheet-{start//9:02}.jpg'
            sheet.save(out / filename)
            sheets.append(filename)
        item['sheets'] = sheets
    results.append(item)
(ROOT / 'notes/portnov/validation.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'pdfs': len(results), 'canonical_pages': sum(r['pages'] for r in results if 'sheets' in r),
                  'issues': [r for r in results if r['issues']]}, ensure_ascii=False))
