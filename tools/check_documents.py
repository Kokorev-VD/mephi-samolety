"""Validate authored documents, render pages and record the released snapshot."""
from pathlib import Path
import sys, json, re, hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'.tools/python'))
import fitz
from PIL import Image, ImageDraw

R=Path(__file__).resolve().parents[1]
specs=[
 '04_Системные_требования/DOC-05_Системные_требования',
 '07_Программные_требования/DOC-06.5_Эль-Гамаль_и_матбиблиотека',
 '09_Архитектура_и_API/DOC-08_Справочник_API',
 '10_Верификация_и_тестирование/DOC-10_План_верификации',
 '05_Трассировка/DOC-09_Матрица',
 '12_Прочее/DOC-14_Покрытие',
 '08_Протоколы_формальных_инспекций/DOC-13.3_Протокол_ФИ-СТ',
]
out=R/'review/rendered';out.mkdir(exist_ok=True)
reports=[]
for n,stem in enumerate(specs):
 p=R/'docs'/stem
 if not Path(str(p)+'.pdf').exists(): continue
 doc=fitz.open(Path(str(p)+'.pdf'))
 # with_suffix cannot handle DOC-06.5 in final component? The full stems have underscores after ID,
 # so use explicit filename extension instead.
 texts=[x.get_text() for x in doc]
 md=Path(str(p)+'.md').read_text(encoding='utf-8')
 ids=set(re.findall(r'\b(?:SR|SWR|TC)-[A-Z]+-\d{3}\b',md))
 printed_text=re.sub(r'(?<=-)\s+(?=[A-Z0-9])','','\n'.join(texts))
 printed=set(re.findall(r'\b(?:SR|SWR|TC)-[A-Z]+-\d{3}\b',printed_text))
 oob=[]
 for i,page in enumerate(doc):
  for b in page.get_text('blocks'):
   if b[0]<-1 or b[1]<-1 or b[2]>page.rect.width+1 or b[3]>page.rect.height+1:
    oob.append({'page':i+1,'bbox':b[:4],'text':b[4][:100]})
  pix=page.get_pixmap(matrix=fitz.Matrix(1,1))
  pix.save(str(out/f'{n:02}-{i+1:03}.png'))
 for start in range(0,len(doc),9):
  sheet=Image.new('RGB',(1260,1830),'#d9dde0');draw=ImageDraw.Draw(sheet)
  for off in range(min(9,len(doc)-start)):
   im=Image.open(out/f'{n:02}-{start+off+1:03}.png');im.thumbnail((400,570))
   x=(off%3)*420+10;y=(off//3)*610+25
   sheet.paste(im,(x,y));draw.text((x,y-18),f'Doc {n+1} / page {start+off+1}',fill='black')
  sheet.save(out/f'sheet-{n:02}-{start//9:02}.jpg')
 reports.append({'file':str(Path(str(p)+'.pdf').relative_to(R)),'pages':len(doc),'missing_ids':sorted(ids-printed),'outside_page':oob,'replacement_characters':sum(t.count('\ufffd') for t in texts)})
(R/'review/validation.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(reports,ensure_ascii=False))
