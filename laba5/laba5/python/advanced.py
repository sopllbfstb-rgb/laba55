from PySide6.QtWidgets import QTableWidgetItem, QListWidget, QAbstractItemView
from psycopg2 import sql
from extra import ident, table, fmt

CMP = ['=', '<>', '>', '>=', '<', '<=']
BASIC = ['TEXT', 'INTEGER', 'NUMERIC', 'BOOLEAN', 'DATE', 'TIMESTAMP']


def install_advanced(Main, query, error, tables, columns, dialog, field, linked, button, results):
    # Подзапрос с необязательной связью с внешней таблицей.
    def subquery_builder(self, parent, grid):
        d, f = dialog(parent, 'Фильтр по подзапросу')
        outer = field(f, 'Внешняя таблица', tables())
        oc = linked(f, 'Внешний столбец', outer)
        op = field(f, 'Оператор', ['ANY', 'ALL', 'EXISTS', 'NOT EXISTS', 'IN'])
        cmp = field(f, 'Сравнение', CMP)
        inner = field(f, 'Вложенная таблица', tables())
        ic = linked(f, 'Столбец вложенного SELECT', inner)
        wc = linked(f, 'Внутреннее условие (необязательно)', inner, True)
        wop = field(f, 'Сравнение внутри', CMP)
        value = field(f, 'Значение')
        corr = linked(f, 'Связь: внутренний столбец', inner, True)
        ref = linked(f, 'Связь: внешний столбец', outer, True)
        def execute():
            mode = op.currentText()
            sub = fmt('SELECT {} FROM {} AS b', sql.SQL('1') if 'EXISTS' in mode else fmt('b.{}', ident(ic.currentText())), table(inner.currentText()))
            conditions, params = [], []
            if wc.currentText():
                conditions.append(fmt('b.{} {} %s', ident(wc.currentText()), sql.SQL(wop.currentText())))
                params.append(value.text())
            if corr.currentText() or ref.currentText():
                conditions.append(fmt('b.{} = a.{}', ident(corr.currentText()), ident(ref.currentText())))
            if conditions:
                sub += sql.SQL(' WHERE ') + sql.SQL(' AND ').join(conditions)
            if 'EXISTS' in mode:
                condition = fmt('{} ({})', sql.SQL(mode), sub)
            elif mode == 'IN':
                condition = fmt('a.{} IN ({})', ident(oc.currentText()), sub)
            else:
                condition = fmt('a.{} {} {} ({})', ident(oc.currentText()), sql.SQL(cmp.currentText()), sql.SQL(mode), sub)
            q = fmt('SELECT a.* FROM {} AS a WHERE {}', table(outer.currentText()), condition)
            names, rows = query(q, params, True)
            grid.setSortingEnabled(False)
            grid.clear(); grid.setColumnCount(len(names)); grid.setHorizontalHeaderLabels(names); grid.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, v in enumerate(row):
                    grid.setItem(i, j, QTableWidgetItem('NULL' if v is None else str(v)))
            grid.resizeColumnsToContents(); grid.setSortingEnabled(True)
            d.accept()
        button(f, d, 'Применить фильтр', execute)
        d.exec()

    # SELECT, группировка и вычисляемые столбцы.
    def select_builder(self):
        d, f = dialog(self, 'Конструктор SELECT')
        t = field(f, 'Таблица', tables())
        selected = QListWidget(); selected.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        f.addRow('Столбцы выборки', selected)
        def refresh():
            selected.clear(); selected.addItems(columns(t.currentText()))
        t.currentTextChanged.connect(refresh); refresh()
        wc = linked(f, 'WHERE: столбец', t, True)
        wop = field(f, 'WHERE: сравнение', CMP); wv = field(f, 'WHERE: значение')
        group = linked(f, 'GROUP BY', t, True)
        agg = field(f, 'Агрегат', ['', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX'])
        ac = linked(f, 'Столбец агрегата', t, True)
        hop = field(f, 'HAVING: сравнение', CMP); hv = field(f, 'HAVING: значение')
        order = linked(f, 'ORDER BY', t, True); direction = field(f, 'Направление', ['ASC', 'DESC'])
        computed = []
        def clear(): computed.clear()
        t.currentTextChanged.connect(clear)
        def case_form():
            w, form = dialog(d, 'CASE')
            c = linked(form, 'WHEN: столбец', t)
            op = field(form, 'Сравнение', CMP + ['IS NULL', 'IS NOT NULL'])
            v = field(form, 'Значение'); yes = field(form, 'THEN'); no = field(form, 'ELSE'); name = field(form, 'Имя результата', default='category')
            def add():
                col = ident(c.currentText())
                cond = fmt('{} {}', col, sql.SQL(op.currentText()))
                p = []
                if op.currentText() not in ['IS NULL', 'IS NOT NULL']:
                    cond += sql.SQL(' %s'); p.append(v.text())
                expr = fmt('CASE WHEN {} THEN %s::text ELSE %s::text END AS {}', cond, ident(name.text()))
                computed.append((expr, p + [yes.text(), no.text()])); w.accept()
            button(form, w, 'Добавить CASE в SELECT', add); w.exec()
        def null_form():
            w, form = dialog(d, 'COALESCE / NULLIF')
            c = linked(form, 'Столбец', t); op = field(form, 'Функция', ['COALESCE', 'NULLIF'])
            v = field(form, 'Значение'); name = field(form, 'Имя результата', default='new_value')
            def add():
                expr = fmt('{}({}, %s) AS {}', sql.SQL(op.currentText()), ident(c.currentText()), ident(name.text()))
                computed.append((expr, [v.text()])); w.accept()
            button(form, w, 'Добавить в SELECT', add); w.exec()
        button(f,d,'Конструктор CASE',case_form); button(f,d,'COALESCE / NULLIF',null_form); button(f,d,'Очистить вычисляемые столбцы',clear)
        def execute():
            chosen = [i.text() for i in selected.selectedItems()]; g = group.currentText(); a = agg.currentText()
            if g and not chosen: chosen = [g]
            if (a or g) and any(x != g for x in chosen): raise ValueError('Обычные столбцы должны входить в GROUP BY')
            if computed and (a or g): raise ValueError('Вычисляемые столбцы используйте в выборке без группировки')
            parts = [ident(x) for x in chosen]; params = []
            if a:
                if not ac.currentText() and a != 'COUNT': raise ValueError('Выберите столбец агрегата')
                expr = fmt('{}({})', sql.SQL(a), ident(ac.currentText()) if ac.currentText() else sql.SQL('*'))
                parts.append(fmt('{} AS result', expr))
            for expr2, p in computed: parts.append(expr2); params.extend(p)
            q = fmt('SELECT {} FROM {}', sql.SQL(', ').join(parts) if parts else sql.SQL('*'), table(t.currentText()))
            if wc.currentText():
                q += fmt(' WHERE {} {} %s', ident(wc.currentText()), sql.SQL(wop.currentText())); params.append(wv.text())
            if g: q += fmt(' GROUP BY {}', ident(g))
            if hv.text():
                if not a: raise ValueError('Для HAVING выберите агрегат')
                q += fmt(' HAVING {} {} %s', expr, sql.SQL(hop.currentText())); params.append(hv.text())
            if order.currentText(): q += fmt(' ORDER BY {} {}', ident(order.currentText()), sql.SQL(direction.currentText()))
            results(d, q, params)
        button(f,d,'ROLLUP / CUBE / GROUPING SETS',self.grouping)
        button(f,d,'Оконные функции RANK / LAG / LEAD',self.window_functions)
        button(f,d,'Выполнить SELECT',execute); d.exec()

    # Создание и управление типами PostgreSQL.
    def types_builder(self):
        d, f = dialog(self, 'Пользовательские типы')
        existing = field(f, 'Существующие типы', [])
        name = field(f, 'Имя нового типа / таблицы')
        kind = field(f, 'Вид типа', ['ENUM', 'Составной'])
        labels = field(f, 'Значения ENUM через запятую')
        attr = field(f, 'Имя поля')
        typ = field(f, 'Тип поля', BASIC)
        fields = []
        def refresh():
            rows = query("SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_class c ON c.oid=t.typrelid WHERE n.nspname='ddos_ai' AND (t.typtype='e' OR (t.typtype='c' AND c.relkind='c')) ORDER BY 1", read=True)[1]
            existing.clear(); existing.addItems([r[0] for r in rows])
            typ.clear(); typ.addItems(BASIC + ['ddos_ai.' + r[0] for r in rows])
        def add_field():
            ty = typ.currentText()
            fields.append(fmt('{} {}', ident(attr.text()), table(ty[8:]) if ty.startswith('ddos_ai.') else sql.SQL(ty)))
            attr.clear()
        def create_type():
            if kind.currentText() == 'ENUM':
                vals = [sql.Literal(x.strip()) for x in labels.text().split(',') if x.strip()]
                if not vals: raise ValueError('Введите значения ENUM')
                q = fmt('CREATE TYPE {} AS ENUM ({})', table(name.text()), sql.SQL(', ').join(vals))
            else:
                if not fields: raise ValueError('Добавьте поля составного типа')
                q = fmt('CREATE TYPE {} AS ({})', table(name.text()), sql.SQL(', ').join(fields))
            query(q); fields.clear(); refresh()
        def create_table():
            if not fields: raise ValueError('Добавьте поля таблицы')
            query(fmt('CREATE TABLE {} ({})', table(name.text()), sql.SQL(', ').join(fields))); fields.clear()
        button(f,d,'Добавить поле в список',add_field)
        button(f,d,'Очистить список полей',fields.clear)
        button(f,d,'Создать тип',create_type)
        button(f,d,'Создать таблицу из списка полей',create_table)
        def drop():
            query(fmt('DROP TYPE {}', table(existing.currentText()))); refresh()
        def rename():
            query(fmt('ALTER TYPE {} RENAME TO {}', table(existing.currentText()), ident(name.text()))); refresh()
        def show():
            results(d, "SELECT t.typname AS type_name, t.typtype AS kind, e.enumlabel AS enum_value, a.attname AS attribute, format_type(a.atttypid,a.atttypmod) AS attribute_type FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace LEFT JOIN pg_enum e ON e.enumtypid=t.oid LEFT JOIN pg_attribute a ON a.attrelid=t.typrelid AND a.attnum>0 AND NOT a.attisdropped WHERE n.nspname='ddos_ai' AND t.typname=%s", (existing.currentText(),))
        button(f,d,'Просмотреть тип',show); button(f,d,'Переименовать тип',rename); button(f,d,'Удалить тип',drop)
        refresh(); d.exec()
    for fn in (subquery_builder, select_builder, types_builder):
        def wrapped(self, *args, fn=fn):
            try: fn(self, *args) if fn.__name__ == 'subquery_builder' else fn(self)
            except Exception as e: error(self,e)
        setattr(Main, fn.__name__, wrapped)
