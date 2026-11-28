from PySide6.QtWidgets import QListWidget, QAbstractItemView, QSpinBox
from psycopg2 import sql
from extra import ident, table, fmt


def install_windows(Main, query, error, tables, columns, dialog, field, linked, button, results):
    def window_functions(self):
        d, f = dialog(self, 'Оконные функции RANK / LAG / LEAD')
        d.resize(740, 650)
        t = field(f, 'Таблица', tables())
        fn = field(f, 'Функция', ['RANK', 'LAG', 'LEAD'])
        target = field(f, 'Столбец LAG / LEAD', [])
        partition = QListWidget()
        partition.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        f.addRow('PARTITION BY (пусто — все строки)', partition)
        order_col = field(f, 'Столбец ORDER BY', [])
        direction = field(f, 'Направление', ['ASC', 'DESC'])
        order_list = QListWidget(); f.addRow('Порядок сортировки', order_list)
        ordering = []
        offset = QSpinBox(); offset.setRange(1, 1000000); offset.setValue(1)
        f.addRow('Смещение LAG / LEAD', offset)
        def clear_order():
            ordering.clear(); order_list.clear()
        def update():
            cs = columns(t.currentText()) if t.currentText() else []
            for w in (target, order_col):
                w.clear(); w.addItems(cs)
            partition.clear(); partition.addItems(cs); clear_order()
        def toggle():
            enabled = fn.currentText() != 'RANK'
            target.setEnabled(enabled); offset.setEnabled(enabled)
        def add_order():
            c = order_col.currentText()
            if not c: raise ValueError('Выберите столбец сортировки')
            if any(x[0] == c for x in ordering): raise ValueError('Столбец уже добавлен')
            order = direction.currentText()
            ordering.append((c, order)); order_list.addItem(c + ' ' + order)
        def execute():
            if not t.currentText(): raise ValueError('Выберите таблицу')
            orders = ordering or [(order_col.currentText(), direction.currentText())]
            if not orders[0][0]: raise ValueError('Выберите ORDER BY')
            ps = [i.text() for i in partition.selectedItems()]
            sorting = sql.SQL(', ').join(fmt('{} {}', ident(c), sql.SQL(s)) for c,s in orders)
            parts = sql.SQL('')
            if ps: parts = fmt('PARTITION BY {} ', sql.SQL(', ').join(ident(c) for c in ps))
            over = fmt('{}ORDER BY {}', parts, sorting)
            a = fn.currentText(); params = ()
            if a == 'RANK': expr = sql.SQL('RANK()')
            else:
                expr = fmt('{}({}, %s)', sql.SQL(a), ident(target.currentText()))
                params = (offset.value(),)
            alias = 'window_' + a.lower()
            existing = set(columns(t.currentText()))
            while alias in existing: alias += '_result'
            display_order = sql.SQL(', ').join([ident(c) for c in ps] + [sorting])
            q = fmt('SELECT *, {} OVER ({}) AS {} FROM {} ORDER BY {}', expr, over, ident(alias), table(t.currentText()), display_order)
            results(d, q, params)
        button(f,d,'Добавить столбец сортировки',add_order)
        button(f,d,'Очистить порядок сортировки',clear_order)
        button(f,d,'Выполнить оконную функцию',execute)
        t.currentTextChanged.connect(update); fn.currentTextChanged.connect(toggle)
        update(); toggle(); d.exec()
    def wrapped(self):
        try: window_functions(self)
        except Exception as e: error(self,e)
    Main.window_functions = wrapped
