from PySide6.QtWidgets import QListWidget, QAbstractItemView, QMessageBox
from psycopg2 import sql
from extra import ident, table, fmt


def install_reports(Main, query, error, tables, columns, dialog, field, linked, button, results):
    def picker(f, label):
        w = QListWidget()
        w.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        f.addRow(label, w)
        return w

    def chosen(w):
        return [i.text() for i in w.selectedItems()]

    def names(cols):
        return sql.SQL(', ').join(ident(c) for c in cols)

    def relations():
        return [r[0] for r in query("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ddos_ai' AND c.relkind IN ('r','p','v','m') ORDER BY 1", read=True)[1]]

    def relation_columns(t):
        return [r[0] for r in query("SELECT a.attname FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ddos_ai' AND c.relname=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum", (t,), True)[1]]

    def grouping(self):
        d, f = dialog(self, 'Расширенная группировка')
        t = field(f, 'Таблица', relations())
        mode = field(f, 'Вид группировки', ['ROLLUP', 'CUBE', 'GROUPING SETS'])
        cols = picker(f, 'Столбцы группировки (по порядку таблицы)')
        sets = []
        listing = QListWidget(); f.addRow('Наборы группировки', listing)
        ac = field(f, 'Столбец агрегата', [])
        agg = field(f, 'Функция', ['COUNT','SUM','AVG','MIN','MAX'])
        def update():
            cs = relation_columns(t.currentText()); cols.clear(); cols.addItems(cs)
            ac.clear(); ac.addItems([''] + cs); sets.clear(); listing.clear()
        t.currentTextChanged.connect(update); update()
        def add():
            s = chosen(cols); sets.append(s); listing.addItem('(' + ', '.join(s) + ')')
        def clear():
            sets.clear(); listing.clear()
        button(f,d,'Добавить набор (пустой — общий итог)',add)
        button(f,d,'Очистить наборы',clear)
        def execute():
            m = mode.currentText(); cs = chosen(cols)
            if m == 'GROUPING SETS':
                if not sets: raise ValueError('Добавьте наборы группировки')
                cs = list(dict.fromkeys(c for s in sets for c in s))
                group = fmt('GROUPING SETS ({})', sql.SQL(', ').join(fmt('({})', names(s)) for s in sets))
            else:
                if not cs: raise ValueError('Выберите столбцы')
                group = fmt('{} ({})', sql.SQL(m), names(cs))
            a = agg.currentText(); c = ac.currentText()
            if not c and a != 'COUNT': raise ValueError('Выберите столбец агрегата')
            parts = [ident(c) for c in cs]
            parts.append(fmt('{}({}) AS total', sql.SQL(a), ident(c) if c else sql.SQL('*')))
            if cs: parts.append(fmt('GROUPING({}) AS grouping_level', names(cs)))
            results(d, fmt('SELECT {} FROM {} GROUP BY {}', sql.SQL(', ').join(parts), table(t.currentText()), group))
        button(f,d,'Выполнить группировку',execute); d.exec()

    def views(self):
        d,f = dialog(self,'Представления VIEW / MATERIALIZED VIEW')
        existing = field(f,'Существующие представления',[])
        name = field(f,'Имя представления')
        kind = field(f,'Вид',['VIEW','MATERIALIZED VIEW'])
        source = field(f,'Источник',relations())
        cols = picker(f,'Столбцы (пусто — все)')
        wc = field(f,'Условие: столбец',[])
        op = field(f,'Сравнение',['=','<>','>','>=','<','<='])
        val = field(f,'Значение')
        objects = {}
        def update():
            cs = relation_columns(source.currentText()); cols.clear(); cols.addItems(cs); wc.clear(); wc.addItems(['']+cs)
        def refresh():
            objects.clear()
            objects.update(query("SELECT c.relname,c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ddos_ai' AND c.relkind IN ('v','m') ORDER BY 1",read=True)[1])
            existing.clear(); existing.addItems(list(objects)); source.clear(); source.addItems(relations()); update()
        source.currentTextChanged.connect(update)
        def selection():
            n = existing.currentText()
            if n not in objects: raise ValueError('Выберите представление')
            return n, 'MATERIALIZED VIEW' if objects[n]=='m' else 'VIEW'
        def definition():
            cs = chosen(cols); q = fmt('SELECT {} FROM {}',names(cs) if cs else sql.SQL('*'),table(source.currentText()))
            if wc.currentText(): q += fmt(' WHERE {} {} {}',ident(wc.currentText()),sql.SQL(op.currentText()),sql.Literal(val.text()))
            return q
        def create():
            query(fmt('CREATE {} {} AS {}',sql.SQL(kind.currentText()),table(name.text()),definition())); refresh()
        def replace():
            n,k = selection()
            if k != 'VIEW': raise ValueError('Для материализованного представления используйте REFRESH')
            if source.currentText() == n: raise ValueError('Представление не может ссылаться на себя')
            query(fmt('CREATE OR REPLACE VIEW {} AS {}',table(n),definition())); refresh()
        def show():
            n,k = selection(); results(d,fmt('SELECT * FROM {}',table(n)))
        def structure():
            n,k = selection(); results(d,"SELECT a.attname AS column_name, format_type(a.atttypid,a.atttypmod) AS data_type FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ddos_ai' AND c.relname=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum",(n,))
        def renew():
            n,k = selection()
            if k != 'MATERIALIZED VIEW': raise ValueError('Обычное VIEW обновляется автоматически')
            query(fmt('REFRESH MATERIALIZED VIEW {}',table(n))); QMessageBox.information(d,'Готово','Данные обновлены')
        def rename():
            n,k = selection(); query(fmt('ALTER {} {} RENAME TO {}',sql.SQL(k),table(n),ident(name.text()))); refresh()
        def drop():
            n,k = selection()
            if QMessageBox.question(d,'Подтверждение','Удалить представление?') == QMessageBox.StandardButton.Yes:
                query(fmt('DROP {} {}',sql.SQL(k),table(n))); refresh()
        for title,fn in [('Создать представление',create),('Изменить определение VIEW',replace),('Просмотреть структуру',structure),('Просмотреть данные',show),('REFRESH MATERIALIZED VIEW',renew),('Переименовать',rename),('Удалить',drop)]: button(f,d,title,fn)
        refresh(); d.exec()

    def cte(self):
        d,f = dialog(self,'Конструктор CTE (WITH)')
        base = relations(); blocks = {}; listing = QListWidget(); f.addRow('Блоки WITH',listing)
        name = field(f,'Имя блока',default='step1')
        source = field(f,'Источник (таблица или предыдущий CTE)',base)
        cols = picker(f,'Столбцы (пусто — все)')
        wc = field(f,'WHERE: столбец',[]); op = field(f,'Сравнение',['=','<>','>','>=','<','<=']); val = field(f,'Значение')
        output = field(f,'Итоговый блок',[])
        def prefix():
            return fmt('WITH {} ',sql.SQL(', ').join(fmt('{} AS ({})',ident(n),q) for n,(q,cs) in blocks.items()))
        def update():
            s = source.currentText(); cs = blocks[s][1] if s in blocks else relation_columns(s)
            cols.clear(); cols.addItems(cs); wc.clear(); wc.addItems(['']+cs)
        source.currentTextChanged.connect(update); update()
        def add():
            n = name.text().strip(); ident(n)
            if n in blocks or n in base: raise ValueError('Имя уже используется')
            s = source.currentText(); cs = chosen(cols) or (blocks[s][1] if s in blocks else relation_columns(s))
            q = fmt('SELECT {} FROM {}',names(cs),ident(s) if s in blocks else table(s))
            if wc.currentText(): q += fmt(' WHERE {} {} {}',ident(wc.currentText()),sql.SQL(op.currentText()),sql.Literal(val.text()))
            blocks[n] = (q,cs); listing.addItem(n+' ← '+s); source.addItem(n); output.addItem(n); output.setCurrentText(n); name.setText('step'+str(len(blocks)+1))
        def clear():
            blocks.clear(); listing.clear(); source.clear(); source.addItems(base); output.clear(); update()
        def execute():
            if not blocks: raise ValueError('Добавьте блок CTE')
            results(d,prefix()+fmt('SELECT * FROM {}',ident(output.currentText())))
        button(f,d,'Добавить блок WITH',add); button(f,d,'Очистить блоки',clear); button(f,d,'Выполнить WITH',execute); d.exec()
    for fn in (grouping,views,cte):
        def wrapped(self, checked=False, fn=fn):
            try: fn(self)
            except Exception as e: error(self,e)
        setattr(Main,fn.__name__,wrapped)
