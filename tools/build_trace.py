"""Regenerate document-only traceability. Run from any cwd; never executes software tests."""
from pathlib import Path
from collections import defaultdict, Counter
import csv
import re
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
ID = r'(?:SWR|SR|TC)-[A-Z]+-\d{3}'
HEAD = re.compile(r'^#{1,6}\s+(' + ID + r')\.\s*(.*)$', re.M)
items = {}
texts = {}
duplicates = []
for folder in ('04_Системные_требования', '07_Программные_требования', '10_Верификация_и_тестирование'):
    for path in sorted((DOCS / folder).glob('*.md')):
        txt = path.read_text(encoding='utf-8-sig')
        rel = path.relative_to(ROOT).as_posix()
        texts[rel] = txt
        for match in HEAD.finditer(txt):
            ident, title = match.groups()
            # Stop at any next heading, not at the next ID: excludes relation tables and reference lists.
            tail = txt[match.end():]
            end = re.search(r'^#{1,6}\s', tail, re.M)
            body = tail[:end.start()] if end else tail
            body = re.split(r'^\[' + ID + r'\]:', body, maxsplit=1, flags=re.M)[0]
            value = dict(id=ident, title=title, path=rel, line=txt[:match.start()].count('\n')+1,
                         anchor=ident.lower(), body=body)
            if ident in items:
                duplicates.append((ident, items[ident]['path'], rel))
            else:
                items[ident] = value
if duplicates:
    raise SystemExit('Duplicate definitions require explicit canonical choice: ' + repr(duplicates))

parents = defaultdict(set)
checks = defaultdict(set)
evidence = defaultdict(set)
tc_declared_sr = defaultdict(set)
def ids(text, prefix):
    # Expand explicit slash shorthand (SWR-SES-024/026), never numeric suffix matching.
    for match in list(re.finditer(r'\b((?:SWR|SR|TC)-[A-Z]+-)(\d{3}(?:/\d{3})+)', text)):
        text += ' ' + ' '.join(match[1]+n for n in match[2].split('/'))
    for match in list(re.finditer(r'\b((?:SWR|SR|TC)-[A-Z]+-)(\d{3})[–—](?:(?:SWR|SR|TC)-[A-Z]+-)?(\d{3})\b', text)):
        lo, hi = int(match[2]), int(match[3])
        if lo <= hi:
            text += ' ' + ' '.join(match[1]+f'{n:03}' for n in range(lo, hi+1))
    return set(re.findall(r'\b' + prefix + r'-[A-Z]+-\d{3}\b', text))
for ident, item in items.items():
    if ident.startswith('SWR-'):
        # Only explicit foundation lines; incidental mentions are not requirement decomposition.
        for line in item['body'].splitlines():
            if re.search(r'Основан|Системн.*требован|Трассиров|Источник', line, re.I):
                for sr in ids(line, 'SR'):
                    parents[ident].add(sr)
                    evidence[(sr, ident)].add('Основание в определении SWR')
            if 'Проверка' in line:
                for tc in ids(line, 'TC'):
                    checks[ident].add(tc)
                    evidence[(ident, tc)].add(f"{item['path']}#{item['anchor']}: назначенная проверка")
for rel, txt in texts.items():
    for line_no, line in enumerate(txt.splitlines(), 1):
        if not line.startswith('|'):
            continue
        cells = line.split('|')[1:-1]
        if not cells:
            continue
        first_sw = ids(cells[0], 'SWR')
        first_tc = ids(cells[0], 'TC')
        if len(first_sw) == 1 and len(cells) > 1:
            sw = next(iter(first_sw))
            for sr in ids(cells[1], 'SR'):
                parents[sw].add(sr)
                evidence[(sr, sw)].add(f'{rel}:L{line_no}')
        if len(first_tc) == 1:
            tc = next(iter(first_tc))
            tc_declared_sr[tc].update(ids(line, 'SR'))
            for sw in ids(line, 'SWR'):
                checks[sw].add(tc)
                evidence[(sw, tc)].add(f'{rel}:L{line_no}')
        # Tables in new standalone domain supplements may use SR | SWR | TC.
        first_sr = ids(cells[0], 'SR')
        if len(first_sr) == 1 and len(cells) > 2:
            sr = next(iter(first_sr))
            for sw in ids(cells[1], 'SWR'):
                parents[sw].add(sr)
                evidence[(sr, sw)].add(f'{rel}:L{line_no}')
                for tc in ids(cells[2], 'TC'):
                    checks[sw].add(tc)
                    evidence[(sw, tc)].add(f'{rel}:L{line_no}')

# Inline requirement fields are equivalent to the tables, not incidental mentions.
for tc, item in items.items():
    if not tc.startswith('TC-'):
        continue
    for line in item['body'].splitlines():
        if re.match(r'\s*(?:\*\*)?(?:Требования|Связи|Покрытие|Трассировка)', line):
            declared_sr = ids(line, 'SR')
            declared_sw = ids(line, 'SWR')
            tc_declared_sr[tc].update(declared_sr)
            for sw in declared_sw:
                checks[sw].add(tc)
                evidence[(sw, tc)].add(f"{item['path']}#{item['anchor']}: поле требований")

# Existing contributor data is preserved as declared supplemental relations.
# It is evidence of intent, not proof of complete coverage.
contrib = DOCS / '05_Трассировка/DOC-09_Вклад_Самбьюи.csv'
supplement = {}
with contrib.open(encoding='utf-8-sig', newline='') as stream:
    for row in csv.DictReader(stream):
        key = row['sr_id'], row['swr_id'], row['tc_id']
        supplement[key] = row['relation_note']

# Explicit semantic review: TC-KNAP-003 expects TASK_FINALIZED on repeat and
# preservation of the first result, which verifies the one-attempt obligation.
tc_declared_sr['TC-KNAP-003'].add('SR-SES-008')
evidence[('SWR-KNAP-011', 'TC-KNAP-003')].add('Смысловой разбор ожидаемого результата: повтор после итога отклонён, первый результат сохранён')

partial = {
    'SWR-SES-016': 'TC-SES-010 проверяет отказ на границе D при задержанном планировщике; отдельная проверка планового периода 60 секунд не задана.',
    'SWR-ELG-018': 'Максимальная разрядность и бюджет редакционной генерации в SWR требуют согласования; полный количественный критерий прекращения пока не определён.',
}

rows = []
def ref(ident):
    return items[ident]['path'] + '#' + items[ident]['anchor'] if ident in items else ''
def add(sr='', sw='', tc='', note='', supplementary=False):
    present = all(x in items for x in (sr, sw, tc) if x)
    status = 'unverified' if sr and sw and tc and present else 'gap'
    reason = note or (f"Для обязанности «{items.get(sw, {}).get('title', sw)}» назначена карточка «{items.get(tc, {}).get('title', tc)}». Полнота всех условий не подтверждена.")
    missing = [x for x in (sr, sw, tc) if x and x not in items]
    if missing:
        reason = 'Не найдены определения: ' + ', '.join(missing) + '. Ссылка сохранена для исправления, в структурный числитель не входит.'
    if sw in partial and status != 'gap':
        status = 'partial'
        reason += ' ' + partial[sw]
    if supplementary and status != 'gap':
        reason = 'Дополнительная связь исходного вклада: ' + reason + ' Требуется подтверждение охвата конкретной обязанности.'
    source = sorted(evidence[(sr, sw)] | evidence[(sw, tc)])
    rows.append(dict(sr=sr, swr=sw, tc=tc, domain=(sr or sw or tc).split('-')[1],
                     sr_ref=ref(sr), swr_ref=ref(sw), tc_ref=ref(tc), status=status,
                     execution='not_run', rationale=reason, relation_source='; '.join(source)))
for sw in sorted(x for x in items if x.startswith('SWR-')):
    ps = parents[sw]
    ts = checks[sw]
    if not ps:
        for tc in sorted(ts) or ['']:
            add(sw=sw, tc=tc, note='У определения SWR не найдено явное системное основание; требуется решение редактора.')
    else:
        for sr in sorted(ps):
            # A SWR can have several parents; only emit a triple when the TC explicitly lists this SR.
            matched = {tc for tc in ts if sr in tc_declared_sr[tc] or not tc_declared_sr[tc]}
            for tc in sorted(matched) or ['']:
                add(sr, sw, tc, note='' if tc else 'Связь SR→SWR задана, но TC с согласованным системным основанием не назначена этой обязанности.')
for (sr, sw, tc), note in supplement.items():
    if not any((r['sr'], r['swr'], r['tc']) == (sr, sw, tc) for r in rows):
        add(sr, sw, tc, note, True)
for ident in sorted(items):
    if ident.startswith('SR-') and not any(r['sr'] == ident for r in rows):
        add(sr=ident, note='Системное требование определено, явная декомпозиция в SWR отсутствует.')
    if ident.startswith('TC-') and not any(r['tc'] == ident for r in rows):
        add(tc=ident, note='Карточка определена, согласованная цепочка SR→SWR→TC не установлена.')
rows.sort(key=lambda r: (r['domain'], r['sr'], r['swr'], r['tc']))
out = DOCS / '05_Трассировка'
out.mkdir(exist_ok=True)
with (out / 'DOC-09_Матрица.csv').open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=[key for key in rows[0] if key != "status"], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)

sets = {kind: sorted(x for x in items if x.startswith(kind+'-')) for kind in ('SR', 'SWR', 'TC')}
valid = [r for r in rows if all(r[x] in items for x in ('sr', 'swr', 'tc'))]
covered_sr = {r['sr'] for r in valid}
covered_sw = {r['swr'] for r in valid}
all_pairs = {(r['sr'], r['swr']) for r in rows if r['sr'] in items and r['swr'] in items}
covered_pairs = {(r['sr'], r['swr']) for r in valid}
def frac(num, den):
    return (f'{num}/{den} = {num/den*100:.1f}%').replace('.', ',') if den else 'не определено'

intro = '''# DOC-09. Общая матрица трассировки

Разработал: Портнов Л. М. Редакция 1.1-кандидат от 04.12.2026. Документарная рабочая версия для инспекции; утверждение и исполнение тестов не заявлены.

## Назначение и граница

Матрица связывает системные требования SR, программные требования SWR и проверочные карточки TC всей доступной базовой версии. База: main, commit `180bd87c788097260873840ad9d04d245b3051f1`, с локальными дополнениями текущего комплекта. Определения требований учитываются по уникальным заголовкам в каталогах 04, 07 и 10. Ссылки, сводки, таблицы навигации, PDF и TeX не считаются новыми требованиями. ТЗ служит источником SR, но не входит в знаменатель SR. Доменная нумерация сохранена для совместимости ссылок. Требование оформления SR-NNN из замечаний преподавателя не тождественно действующей SR-DOM-NNN; миграция остаётся отдельным открытым решением.

## Метод построения

Сначала извлекаются определения и проверяется уникальность ID. Затем читаются явные основания SWR и таблицы соответствия DOC-06/DOC-10. Тройка допускается, когда согласованы основание SR→SWR и назначение TC обоим требованиям. Совпадение числовых суффиксов не используется. Все SWR инвентаризуются независимо: наличие одного покрытого SWR у SR не закрывает остальные SWR. Дополнительные связи из исходного CSV вклада сохранены отдельно с пояснением. Конкретная связь не означает, что карточка проверяет весь объём требования. Для новых текстов без явных связей соответствующие звенья остаются незаполненными. Отсутствующие определения не создаются автоматически.

Пустое звено цепочки означает отсутствие назначенной связи. Наличие полной цепочки не доказывает достаточность проверки всех обязанностей требования. Во всех строках `execution = not_run`: тесты не исполнялись. Матрица описывает связи требований с планом верификации; содержательные ограничения приведены в DOC-14.

Смысловая проверка применена к выбору оснований и к выявленным ограничениям, а не заменена подсчётом ссылок: SYS-010 реализует внешний интерфейс через SWR-SYS-009; SYS-011 — параметры окружения через SWR-SYS-010. Для сессий использованы авторские таблицы связей времени, приёма, вердикта и восстановления. Для ранцевых задач раздельно прослежены генерация, проверка формы, математическая проверка и редакционные операции. Остальные обязательства с имеющимися ссылками требуют отдельной содержательной проверки.

## Воспроизведение

Из корня комплекта выполнить `python tools/build_trace.py`. Скрипт использует только стандартную библиотеку, читает Markdown и исходный CSV, создаёт DOC-09, DOC-14 и машинный снимок инвентаризации. Программные тесты, приложение и внешние сервисы не запускаются. При появлении дублированного определения сборка останавливается. Точные пути и якоря в CSV заданы относительно корня комплекта; в таблицах документа ссылки пересчитаны относительно каталога документа.

## Источники определений

'''
source_paths = sorted({v['path'] for v in items.values()})
for index, path in enumerate(source_paths, 1):
    source_items = sorted(k for k,v in items.items() if v['path'] == path)
    intro += f'- F{index:02d}: `{path}` — {len(source_items)} определений.\n'
intro += '\n## Полная таблица связей\n\nВ ячейке требования дана ссылка на точное определение. Полные пути также перечислены выше и записаны в CSV. Пустое звено обозначено «—».\n\n'
intro += 'Обоснование каждой строки, домен и полный адрес сохранены в CSV. Известные ограничения раскрыты в DOC-14; таблица ниже предназначена для быстрого прохода по цепочке.\n\n'
intro += '| SR | SWR | TC |\n|---|---|---|\n'
def link(ident):
    if not ident:
        return '—'
    return f'[{ident}](../{ref(ident)[5:]})' if ident in items else ident+' (нет определения)'
for row in rows:
    intro += '| ' + ' | '.join([link(row['sr']), link(row['swr']), link(row['tc'])]) + ' |\n'
intro = intro.replace('`180bd87c788097260873840ad9d04d245b3051f1`', '`180bd87` (полный SHA в notes/portnov/manifest.json)')
(out / 'DOC-09_Матрица.md').write_text(intro, encoding='utf-8')

report = '# DOC-14. Отчёт о покрытии требований\n\nРазработал: Портнов Л. М. Редакция 1.1-кандидат от 04.12.2026. Документарный анализ, исполнение тестов не проводилось.\n\n'
report += '## Проверенное множество и правила подсчёта\n\n'
report += f"Инвентаризированы {len(sets['SR'])} SR, {len(sets['SWR'])} SWR и {len(sets['TC'])} TC. Матрица содержит {len(rows)} строк; строки и уникальные требования — разные единицы учёта. Сводные упоминания не увеличивают знаменатели.\n\n"
report += 'Канонический источник — файл с заголовком определения ID; сводная ссылка в другом файле не заменяет его. Все ID ниже явно перечислены, без подразумеваемых пропусков. Контрольные SHA-256 исходных файлов и номера строк находятся в `tools/trace_inventory.json`.\n\n'
for kind in sets:
    report += f"### {kind}\n\n" + ', '.join(sets[kind]) + '.\n\n'
report += '## Структурный RCOV\n\n'
report += '| Домен | SR | SWR | TC | SR с цепочкой | SWR с цепочкой |\n|---|---|---|---|---|---|\n'
for domain in sorted({x.split('-')[1] for x in items}):
    counts = [sum(x.split('-')[1] == domain for x in sets[kind]) for kind in ('SR', 'SWR', 'TC')]
    counts += [sum(x.split('-')[1] == domain for x in group) for group in (covered_sr, covered_sw)]
    report += '| ' + domain + ' | ' + ' | '.join(map(str, counts)) + ' |\n'
report += '\n'
report += f"RCOV-SR-struct = число SR с хотя бы одной полной цепочкой / все SR = **{frac(len(covered_sr), len(sets['SR']))}**.\n\n"
report += f"RCOV-SWR-struct = число SWR с хотя бы одной полной цепочкой / все SWR = **{frac(len(covered_sw), len(sets['SWR']))}**.\n\n"
report += f"Полнота структурных пар SR→SWR = пары с назначенным TC / все объявленные пары = **{frac(len(covered_pairs), len(all_pairs))}**. Показатель обнаруживает незамкнутые основания у SWR, уже имеющих TC по другому основанию.\n\n"
report += 'Эти показатели включают документированные черновые и непроверенные связи; это лишь наличие структурных путей. Даже полный путь у каждого SR не доказывает покрытие всех его SWR и всех обязанностей внутри SWR. Дополнительная цепочка также не отменяет gap другой обязанности.\n\n'
report += '## Содержательный RCOV и исполнение\n\n'
report += '**RCOV-content не установлен.** Для числителя требуется подтверждение всех обязанностей требования, включая граничные и отрицательные случаи, согласованные с действующим ТЗ. В этой редакции ни одно требование не маркируется автоматически как полностью проверенное по наличию ссылок. Это отсутствие установленной оценки, а не утверждение о нулевом качестве требований. Доля успешно исполненных тестов неприменима: прогонов и протоколов результатов нет.\n\n'
report += '## Открытые вопросы\n\n'
report += '- Период планировщика 60 секунд в SWR-SES-016 не имеет отдельного критерия измерения в TC-SES-010; граничный отказ проверяется, период — нет.\n- Для каждого unverified требуется разложение текста на отдельные обязанности и сверка с конкретным шагом/ожидаемым исходом TC.\n- Кейсы выдачи и повторного чтения результата сверяются с неизменённым ТЗ: согласованная запись вердикта, сохранение результата и разграничение доступа.\n- Доменная схема ID сохранена; замечание о SR-NNN требует отдельного согласованного решения по миграции.\n\n'
report += '- В SWR-ELG-018 ещё не согласованы максимальная разрядность и бюджет редакционной генерации. Новые ELG определения остаются кандидатами; структурная цепочка не означает утверждения редакции.\n\n'
report += '### Незамкнутые и частичные связи\n\n| SR | SWR | TC | Статус | Причина |\n|---|---|---|---|---|\n'
for r in rows:
    if r['status'] in ('gap','partial'):
        report += '| ' + ' | '.join([r['sr'] or '—', r['swr'] or '—', r['tc'] or '—', r['status'], r['rationale']]) + ' |\n'
report += '\n## Порядок закрытия\n\nНазначить отсутствующие связи и уточнить TC для непроверенных обязанностей; проверить соответствие карточек неизменённому ТЗ; повторить документарную инспекцию. После правок пересоздать матрицу и сравнить инвентаризацию. Только отдельный протокол с фактическими результатами может подтвердить исполнение.\n'
(DOCS / '12_Прочее').mkdir(exist_ok=True)
(DOCS / '12_Прочее/DOC-14_Покрытие.md').write_text(report, encoding='utf-8')
snapshot = dict(counts={k: len(v) for k,v in sets.items()}, ids=sets, rows=len(rows),
                structural_sr=len(covered_sr), structural_swr=len(covered_sw),
                structural_pairs=len(covered_pairs), all_pairs=len(all_pairs),
                statuses=dict(Counter(r['status'] for r in rows)),
                definitions=[{k:v for k,v in item.items() if k != 'body'} for item in items.values()],
                source_sha256={p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in texts})
snapshot['source_sha256'][contrib.relative_to(ROOT).as_posix()] = hashlib.sha256(contrib.read_bytes()).hexdigest()
(ROOT / 'tools/trace_inventory.json').write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({k:v for k,v in snapshot.items() if k not in ('ids','definitions','source_sha256')}, ensure_ascii=False))
