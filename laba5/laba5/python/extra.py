from PySide6.QtWidgets import (QDialog,QFormLayout,QComboBox,QLineEdit,QPushButton,QMessageBox,QTableWidget,QTableWidgetItem,QVBoxLayout,QListWidget,QAbstractItemView)
from psycopg2 import sql

# Имена объектов экранируются, значения передаются параметрами.
def ident(s):
    if not s.strip(): raise ValueError('Укажите имя объекта')
    return sql.Identifier(s)
def table(s): return sql.Identifier('ddos_ai',s)
def fmt(s,*args): return sql.SQL(s).format(*args)
def combo(items):
    c=QComboBox(); c.addItems(items); return c

def install(Main, query, error):
    def tables():
        return [r[0] for r in query("SELECT table_name FROM information_schema.tables WHERE table_schema='ddos_ai' AND table_type='BASE TABLE' ORDER BY 1",read=True)[1]]
    def columns(t):
        return [r[0] for r in query("SELECT column_name FROM information_schema.columns WHERE table_schema='ddos_ai' AND table_name=%s ORDER BY ordinal_position",(t,),True)[1]]
    def dialog(parent,title):
        d=QDialog(parent); d.setWindowTitle(title); d.resize(650,450); f=QFormLayout(d); return d,f
    def field(f,label,items=None,default=''):
        w=combo(items) if items is not None else QLineEdit(default); f.addRow(label,w); return w
    def linked(f,label,t,blank=False):
        c=field(f,label,[])
        def update():
            c.clear(); c.addItems(([''] if blank else [])+columns(t.currentText()))
        t.currentTextChanged.connect(update); update(); return c
    def button(f,d,title,action):
        b=QPushButton(title); f.addRow(b)
        def go():
            try: action()
            except Exception as e: error(d,e)
        b.clicked.connect(go)
    def results(parent,q,p=()):
        names,rows=query(q,p,True); d,f=dialog(parent,'Результат запроса'); d.resize(1000,550)
        search=field(f,'Фильтр по всем столбцам'); grid=QTableWidget(len(rows),len(names)); grid.setHorizontalHeaderLabels(names)
        for i,row in enumerate(rows):
            for j,v in enumerate(row):
                item=QTableWidgetItem(); item.setData(0, v if isinstance(v,(int,float)) else ('NULL' if v is None else str(v))); grid.setItem(i,j,item)
        grid.setSortingEnabled(True); grid.resizeColumnsToContents(); f.addRow(grid)
        def filter_rows(s):
            for i in range(grid.rowCount()): grid.setRowHidden(i,not any(s.casefold() in grid.item(i,j).text().casefold() for j in range(grid.columnCount())))
        search.textChanged.connect(filter_rows); grid.horizontalHeader().sortIndicatorChanged.connect(lambda *_: filter_rows(search.text())); f.addRow('SQL',QLineEdit(str(q))); d.exec()
    def alter(self):
        d,f=dialog(self,'ALTER TABLE'); t=field(f,'Таблица',tables()); c=linked(f,'Столбец',t)
        ops=['Добавить столбец','Удалить столбец','Переименовать таблицу','Переименовать столбец','Изменить тип','SET NOT NULL','DROP NOT NULL','ADD UNIQUE','ADD CHECK','ADD FOREIGN KEY','DROP CONSTRAINT']
        op=field(f,'Операция',ops); name=field(f,'Новое имя / имя ограничения'); typ=field(f,'Тип данных',['TEXT','INTEGER','NUMERIC','BOOLEAN','DATE','TIMESTAMP','VARCHAR(100)','TEXT[]']); rt=field(f,'Связанная таблица',tables()); rc=linked(f,'Связанный столбец',rt); cmp=field(f,'CHECK: сравнение',['>','>=','<','<=','=','<>']); val=field(f,'CHECK: значение'); cons=field(f,'Существующее ограничение',[])
        def refresh():
            cons.clear(); cons.addItems([r[0] for r in query("SELECT constraint_name FROM information_schema.table_constraints WHERE table_schema='ddos_ai' AND table_name=%s AND constraint_type IN ('CHECK','UNIQUE','FOREIGN KEY') ORDER BY 1",(t.currentText(),),True)[1]])
        t.currentTextChanged.connect(refresh); refresh()
        def execute():
            a=op.currentText(); T=table(t.currentText()); C=ident(c.currentText()); ty=sql.SQL(typ.currentText()); p=()
            if a==ops[0]: q=fmt('ALTER TABLE {} ADD COLUMN {} {}',T,ident(name.text()),ty)
            elif a==ops[1]: q=fmt('ALTER TABLE {} DROP COLUMN {}',T,C)
            elif a==ops[2]: q=fmt('ALTER TABLE {} RENAME TO {}',T,ident(name.text()))
            elif a==ops[3]: q=fmt('ALTER TABLE {} RENAME COLUMN {} TO {}',T,C,ident(name.text()))
            elif a==ops[4]: q=fmt('ALTER TABLE {} ALTER COLUMN {} TYPE {} USING {}::{}',T,C,ty,C,ty)
            elif a in ops[5:7]: q=fmt('ALTER TABLE {} ALTER COLUMN {} '+a,T,C)
            elif a==ops[7]: q=fmt('ALTER TABLE {} ADD CONSTRAINT {} UNIQUE ({})',T,ident(name.text()),C)
            elif a==ops[8]: q=fmt('ALTER TABLE {} ADD CONSTRAINT {} CHECK ({} {} %s)',T,ident(name.text()),C,sql.SQL(cmp.currentText())); p=(val.text(),)
            elif a==ops[9]: q=fmt('ALTER TABLE {} ADD CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {} ({})',T,ident(name.text()),C,table(rt.currentText()),ident(rc.currentText()))
            else: q=fmt('ALTER TABLE {} DROP CONSTRAINT {}',T,ident(cons.currentText()))
            if QMessageBox.question(d,'Подтверждение','Изменить структуру базы?')!=QMessageBox.StandardButton.Yes: return
            query(q,p); QMessageBox.information(d,'Готово','Изменения сохранены (COMMIT)'); d.accept()
        button(f,d,'Выполнить ALTER TABLE',execute); d.exec()
    def select_builder(self):
        d,f=dialog(self,'Конструктор SELECT'); t=field(f,'Таблица',tables()); selected=QListWidget(); selected.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection); f.addRow('Столбцы (пусто — все)',selected)
        def update(): selected.clear(); selected.addItems(columns(t.currentText()))
        t.currentTextChanged.connect(update); update()
        wc=linked(f,'WHERE: столбец',t,True); compare=field(f,'Условие',['=','<>','>','>=','<','<=']); value=field(f,'Значение'); group=linked(f,'GROUP BY',t,True); agg=field(f,'Агрегат',['','COUNT','AVG','SUM','MIN','MAX']); ac=linked(f,'Столбец агрегата (пусто — COUNT *)',t,True); having=field(f,'HAVING: сравнение',['>','>=','=','<','<=','<>']); hv=field(f,'HAVING: значение (необязательно)'); order=linked(f,'ORDER BY',t,True); direction=field(f,'Направление',['ASC','DESC'])
        def execute():
            g=group.currentText(); a=agg.currentText(); chosen=[i.text() for i in selected.selectedItems()]; p=[]; parts=[ident(x) for x in chosen]
            if g and not chosen: parts=[ident(g)]
            if a:
                if not ac.currentText() and a!='COUNT': raise ValueError('Выберите столбец агрегата')
                expr=fmt(a+'({})',ident(ac.currentText()) if ac.currentText() else sql.SQL('*')); parts.append(fmt('{} AS result',expr))
            q=fmt('SELECT {} FROM {}',sql.SQL(', ').join(parts) if parts else sql.SQL('*'),table(t.currentText()))
            if wc.currentText():
                col=ident(wc.currentText())
                if wc.currentText()=='attack': col=fmt('{}::text',col)
                q+=fmt(' WHERE {} {} %s',col,sql.SQL(compare.currentText())); p.append(value.text())
            if g: q+=fmt(' GROUP BY {}',ident(g))
            if hv.text():
                if not a: raise ValueError('Для HAVING выберите агрегат')
                q+=fmt(' HAVING {} {} %s',expr,sql.SQL(having.currentText())); p.append(hv.text())
            if order.currentText(): q+=fmt(' ORDER BY {} {}',ident(order.currentText()),sql.SQL(direction.currentText()))
            results(d,q,p)
        button(f,d,'Выполнить SELECT',execute); d.exec()
    def search_text(self):
        d,f=dialog(self,'Поиск по тексту'); t=field(f,'Таблица',tables()); c=linked(f,'Столбец',t); op=field(f,'Тип поиска',['LIKE','~','~*','!~','!~*','SIMILAR TO','NOT SIMILAR TO']); pattern=field(f,'Шаблон',default='%Forest%')
        button(f,d,'Найти',lambda:results(d,fmt('SELECT * FROM {} WHERE {}::text {} %s',table(t.currentText()),ident(c.currentText()),sql.SQL(op.currentText())),(pattern.text(),))); d.exec()
    def strings(self):
        d,f=dialog(self,'Строковые функции'); t=field(f,'Таблица',tables()); c=linked(f,'Столбец',t); op=field(f,'Функция',['UPPER','LOWER','TRIM','SUBSTRING','LPAD','RPAD','CONCAT','||']); start=field(f,'Начало подстроки',default='1'); length=field(f,'Длина',default='5'); suffix=field(f,'Дополнение / объединение',default='-')
        def execute():
            C=ident(c.currentText()); a=op.currentText(); p=()
            if a in ['UPPER','LOWER','TRIM']: expr=fmt(a+'({}::text)',C)
            elif a=='SUBSTRING': expr=fmt('SUBSTRING({}::text FROM %s FOR %s)',C); p=(int(start.text()),int(length.text()))
            elif a in ['LPAD','RPAD']: expr=fmt(a+'({}::text,%s,%s)',C); p=(int(length.text()),suffix.text())
            elif a=='CONCAT': expr=fmt('CONCAT({}::text,%s)',C); p=(suffix.text(),)
            else: expr=fmt('{}::text || %s',C); p=(suffix.text(),)
            results(d,fmt('SELECT {} AS original, {} AS result FROM {}',C,expr,table(t.currentText())),p)
        button(f,d,'Показать преобразование',execute); d.exec()
    def join_builder(self):
        d,f=dialog(self,'Мастер JOIN'); t=field(f,'Левая таблица',tables()); c=linked(f,'Левое поле',t); r=field(f,'Правая таблица',tables()); rc=linked(f,'Правое поле',r); kind=field(f,'Тип JOIN',['INNER','LEFT','RIGHT','FULL'])
        if r.count()>1:r.setCurrentIndex(1)
        def execute():
            results(d,fmt('SELECT a.*, b.* FROM {} a {} JOIN {} b ON a.{} = b.{}',table(t.currentText()),sql.SQL(kind.currentText()),table(r.currentText()),ident(c.currentText()),ident(rc.currentText())))
        button(f,d,'Выполнить JOIN',execute); d.exec()
    from windows import install_windows
    install_windows(Main, query, error, tables, columns, dialog, field, linked, button, results)
    from reports import install_reports
    install_reports(Main, query, error, tables, columns, dialog, field, linked, button, results)
    from advanced import install_advanced
    install_advanced(Main, query, error, tables, columns, dialog, field, linked, button, results)
    for fn in (alter,search_text,strings,join_builder):
        def wrapped(self, checked=False, fn=fn):
            try: fn(self)
            except Exception as e: error(self,e)
        setattr(Main,fn.__name__,wrapped)
