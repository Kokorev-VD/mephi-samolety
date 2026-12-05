#!/usr/bin/env python3
"""Сборка редактируемых LaTeX-источников вклада и связанных документов."""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import quote

DOCS = Path(__file__).resolve().parent
REPO = DOCS.parent
BUILD = DOCS / '.build' / 'minasov'
SOURCES = {
 'DOC-03': ('03_ПУКПО_План_управления_конфигурацией/DOC-03_ПУКПО.tex', '03_ПУКПО_План_управления_конфигурацией/ПУКПО.tex'),
 'DOC-04': ('06_Процедура_формальной_инспекции/DOC-04_Процедура_формальной_инспекции.tex', '06_Процедура_формальной_инспекции/Процедура_формальной_инспекции.tex'),
 'DOC-06': ('07_Программные_требования/DOC-06_Программные_требования.tex', '07_Программные_требования/DOC-06_Программные_требования.tex'),
 'DOC-06.2': ('07_Программные_требования/DOC-06.2_Сессии_задач_и_планировщик.tex', '07_Программные_требования/DOC-06.2_Сессии_задач_и_планировщик.tex'),
 'DOC-06.3': ('07_Программные_требования/DOC-06.3_Ранцевые_криптосистемы.tex', '07_Программные_требования/DOC-06.3_Ранцевые_криптосистемы.tex'),
 'DOC-06.4': ('07_Программные_требования/DOC-06.4_Бэкдор.tex', '07_Программные_требования/DOC-06.4_Бэкдор.tex'),
 'DOC-08': ('09_Архитектура_и_API/DOC-08_Справочник_API.tex', '09_Архитектура_и_API/DOC-08_Справочник_API.tex'),
 'DOC-09': ('05_Трассировка/DOC-09_Матрица.tex', '05_Трассировка/DOC-09_Матрица.tex'),
 'DOC-10': ('10_Верификация_и_тестирование/DOC-10_План_верификации.tex', '10_Верификация_и_тестирование/DOC-10_План_верификации.tex'),
 'DOC-11': ('10_Верификация_и_тестирование/DOC-11_Интеграционное_тестирование.tex', '10_Верификация_и_тестирование/DOC-11_Интеграционное_тестирование.tex'),
 'DOC-13.2': ('08_Протоколы_формальных_инспекций/DOC-13.2_ФИ-ПУКПО.tex', '08_Протоколы_формальных_инспекций/DOC-13.2_ФИ-ПУКПО.tex'),
 'Листы': ('08_Протоколы_формальных_инспекций/Листы_проверки_вклада.tex', '08_Протоколы_формальных_инспекций/Листы_проверки_вклада.tex'),
 'DOC-14': ('12_Прочее/DOC-14_Покрытие.tex', '12_Прочее/DOC-14_Покрытие.tex'),
 'ID': ('02_Общие_соглашения/Методика_идентификаторов.tex', 'notes/methodology/Методика_идентификаторов.tex'),
 'Предмет': ('11_Предметные_спецификации/Учебные_задачи.tex', '12_Прочее/Учебные_задачи.tex'),
}

def expand(path):
    text = path.read_text()
    return re.sub(r'\\input\{([^}]+)\}', lambda m: expand((path.parent / m[1]).resolve()), text)

def root_copy(source, destination, mappings):
    text = expand(source)
    replacements = {}
    for canonical, exported in mappings.items():
        old = Path(os.path.relpath(canonical, source.parent)).as_posix()
        new = Path(os.path.relpath(exported, destination.parent)).as_posix()
        for a,b in [(old,new),('./'+old,'./'+new)]:
            replacements[a.replace('_',r'\_')] = b.replace('_',r'\_')
            replacements[quote(a).replace('%',r'\%')] = quote(b).replace('%',r'\%')
            replacements[a] = b
    # Apply once; a replacement must not itself become another source path.
    if replacements:
        pattern = re.compile('|'.join(re.escape(x) for x in sorted(replacements,key=len,reverse=True)))
        text = pattern.sub(lambda m: replacements[m[0]],text)
    def graphics(m):
        path = (source.parent / m[2]).resolve()
        return r'\includegraphics' + (m[1] or '') + '{' + Path(os.path.relpath(path,destination.parent)).as_posix() + '}'
    text = re.sub(r'\\includegraphics(\[[^]]*\])?\{([^}]+)\}',graphics,text)
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(text)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only',nargs='+',choices=list(SOURCES))
    parser.add_argument('--engine',default=os.environ.get('LATEX_ENGINE','xelatex'))
    args=parser.parse_args()
    engine=shutil.which(args.engine)
    if not engine: parser.error('Не найден LaTeX-движок: '+args.engine)
    BUILD.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy()
    env.update(TEXMFVAR=str(BUILD/'texmf-var'),TEXMFCONFIG=str(BUILD/'texmf-config'))
    selected=[(k,v) for k,v in SOURCES.items() if not args.only or k in args.only]
    selected=[(k,v) for k,v in selected if (DOCS/v[0]).exists()]
    mappings={}
    tree=ast.parse((DOCS/'build_pdf.py').read_text())
    records={n.targets[0].id:ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('DOCUMENTS','ROOT_EXPORTS')}
    for doc in records['DOCUMENTS']:
        if doc['id'] in records['ROOT_EXPORTS']:
            mappings[(DOCS/doc['sources'][0]).with_suffix('.pdf')] = REPO/records['ROOT_EXPORTS'][doc['id']]
    for _,(src,dst) in SOURCES.items():mappings[(DOCS/src).with_suffix('.pdf')]=(REPO/dst).with_suffix('.pdf')
    # Preview misreads Cyrillic filenames in GoToR actions; keep an ASCII alias.
    scmp_alias=REPO/'notes/PUKPO.pdf'
    mappings[scmp_alias]=scmp_alias
    id_alias=REPO/'notes/methodology/ID.pdf'
    mappings[id_alias]=id_alias
    def build(item):
        key,(src,dst)=item;source=DOCS/src;out=BUILD/key.replace('.','_');out.mkdir(exist_ok=True)
        for n in (1,2):
            p=subprocess.run([engine,'-interaction=nonstopmode','-halt-on-error','-output-directory='+str(out),source.name],cwd=source.parent,env=env,capture_output=True,text=True)
            (out/f'pass-{n}.txt').write_text(p.stdout+p.stderr)
            if p.returncode:raise RuntimeError(key+'\n'+(p.stdout+p.stderr)[-3000:])
        shutil.copyfile(out/source.with_suffix('.pdf').name,source.with_suffix('.pdf'))
        target=REPO/dst;root_copy(source,target,mappings)
        root_out=out/'export';root_out.mkdir(exist_ok=True)
        for n in (1,2):
            p=subprocess.run([engine,'-interaction=nonstopmode','-halt-on-error','-output-directory='+str(root_out),target.name],cwd=target.parent,env=env,capture_output=True,text=True)
            (root_out/f'pass-{n}.txt').write_text(p.stdout+p.stderr)
            if p.returncode:raise RuntimeError(key+' export\n'+(p.stdout+p.stderr)[-3000:])
        shutil.copyfile(root_out/target.with_suffix('.pdf').name,target.with_suffix('.pdf'))
        record={'id':key,'source':str(source.relative_to(REPO)),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'pdf':str(source.with_suffix('.pdf').relative_to(REPO)),'engine':engine}
        print('Собран '+key,flush=True)
        return record
    with ThreadPoolExecutor(max_workers=3) as executor: report=list(executor.map(build,selected))
    shutil.copyfile(REPO/'03_ПУКПО_План_управления_конфигурацией/ПУКПО.pdf',scmp_alias)
    shutil.copyfile(REPO/'notes/methodology/Методика_идентификаторов.pdf',id_alias)
    (BUILD/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    for src,dst in [
        ('02_Общие_соглашения/Реестр_идентификаторов.csv','notes/methodology/Реестр_идентификаторов.csv'),
        ('05_Трассировка/DOC-09_Матрица.csv','05_Трассировка/DOC-09_Матрица.csv'),
        ('05_Трассировка/DOC-09_Вклад_Минасова.csv','05_Трассировка/DOC-09_Вклад_Минасова.csv'),
        ('08_Протоколы_формальных_инспекций/Снимок_проверки.json','08_Протоколы_формальных_инспекций/Снимок_проверки.json'),
    ]:
        target=REPO/dst;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(DOCS/src,target)
    for base in (DOCS,REPO):
        shutil.copyfile(BUILD/'manifest.json',base/'08_Протоколы_формальных_инспекций/Сборка_вклада.json')

if __name__=='__main__':main()
