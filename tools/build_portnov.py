"""Build the authored deliverables with the project's existing Pandoc/LaTeX pipeline."""
from pathlib import Path
import importlib.util
import sys
sys.dont_write_bytecode = True
import os
from urllib.parse import urlsplit, unquote

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('project_builder',ROOT/'docs/build_pdf.py')
b=importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

entries=[
 ('DOC-06.5','Эль-Гамаль и математическая библиотека','07_Программные_требования/DOC-06.5_Эль-Гамаль_и_матбиблиотека.md'),
 ('DOC-09','Матрица трассировки требований','05_Трассировка/DOC-09_Матрица.md'),
 ('DOC-14','Анализ покрытия требований','12_Прочее/DOC-14_Покрытие.md'),
 ('DOC-13.3','Протокол ФИ-СТ','08_Протоколы_формальных_инспекций/DOC-13.3_Протокол_ФИ-СТ.md'),
]
base_documents=b.DOCUMENTS
portnov_documents=[dict(id=i,title=t,version='0.1' if i=='DOC-13.3' else '1.0-кандидат',date='03.12.2026',author='Портнов Л. М.',change='Подготовлена редакция для рассмотрения командой. Согласование и утверждение ожидаются.',sources=[s]) for i,t,s in entries]
for document in portnov_documents:
    document.update(author='Портнов Л. М.',
                    version='0.4' if document['id']=='DOC-13.3' else '1.1-кандидат',
                    date='04.12.2026',
                    change='Приведено к неизменённому ТЗ версии 1.1; дополнительное условие публикации результатов отменено. Согласование ожидается.')
for document in portnov_documents:
    if document['id']=='DOC-13.3':
        document['change']='Протокол изложен по структуре DOC-13.5: предмет проверки, результаты сверки, замечание и состав инспекции; подготовительный чек-лист исключён.'
        document['previous_changes']=[dict(version='0.3', date='04.12.2026', author='Портнов Л. М.', change='Оформлен Протокол ФИ-СТ: результаты документарной сверки и замечания к разбору; решения участников ожидаются.')]
# Foreign documents are read only, including their generated copies.
b.PROTECTED_DOCUMENT_IDS={document['id'] for document in base_documents if document['id'] not in {'DOC-05','DOC-08','DOC-10'}}
b.DOCUMENTS=base_documents+portnov_documents
for document in portnov_documents:
    b.ROOT_EXPORTS[document['id']]=str(Path(document['sources'][0]).with_suffix('.pdf'))
original_remap=b.remap_link
def package_link(target, origin, document, owners, headings):
    parsed=urlsplit(target)
    if parsed.scheme or target.startswith('//'):
        return target
    dest=(origin.parent/unquote(parsed.path)).resolve() if parsed.path else origin
    fragment=unquote(parsed.fragment)
    if dest in owners:
        return original_remap(target,origin,document,owners,headings)
    if not dest.is_relative_to(ROOT) or not dest.exists():
        raise ValueError('Missing package reference: '+str(dest))
    return Path(os.path.relpath(dest,b.pdf_path(document).parent)).as_posix()+('#'+fragment if fragment else '')
b.remap_link=package_link
for document in portnov_documents:
    if document['id']=='DOC-13.3':
        document['change']='Протокол изложен по структуре DOC-13.5: предмет проверки, результаты сверки, замечание и состав инспекции; подготовительный чек-лист исключён.'
        document['previous_changes']=[dict(version='0.3', date='04.12.2026', author='Портнов Л. М.', change='Оформлен Протокол ФИ-СТ: результаты документарной сверки и замечания к разбору; решения участников ожидаются.')]
release_descriptions = {'DOC-06.5': 'Подготовлены требования к Эль-Гамалю и математической библиотеке: генерация, проверка решения, точные вычисления и диагностика отказов. Принятие ожидается.', 'DOC-09': 'Сведены связи SR → SWR → TC по доступным требованиям и карточкам проверок; указаны пробелы и ограничения трассировки. Исполнение тестов не подтверждается.', 'DOC-14': 'Подготовлен анализ покрытия требований: учтены связи, выявлены пробелы и указаны ограничения полноты проверки. Исполнение тестов не проводилось.', 'DOC-13.3': 'Зафиксированы результаты документарной сверки системных требований, замечание к разбору и плановый состав инспекции. Решение участников ожидается.'}
for document in b.DOCUMENTS:
    if document["id"] in {entry[0] for entry in entries}:
        document.pop("empty_change_log", None)
        document.pop("previous_changes", None)
        document["change"] = release_descriptions[document["id"]]
b.main()
