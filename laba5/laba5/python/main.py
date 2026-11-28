import sys, os
from pathlib import Path
import psycopg2
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton, QDialog, QFormLayout, QLineEdit, QMessageBox, QTableWidget, QTableWidgetItem
ERRORS = {'23505': 'Запись уже существует (UNIQUE)', '23502': 'Обязательное поле пустое (NOT NULL)', '23514': 'Недопустимое значение (CHECK)', '23503': 'Нарушена связь таблиц (FOREIGN KEY)', '22': 'Неверный тип или формат данных', '08': 'Ошибка подключения'}

# Подключение к базе и выполнение запроса
def query(sql, params=None, read=False):
    conn = None
    try:
        conn = psycopg2.connect(host=os.getenv('DB_HOST', 'localhost'), port=os.getenv('DB_PORT', '5432'), dbname=os.getenv('DB_NAME', 'ddos_lab2'), user=os.getenv('DB_USER', 'postgres'), password=os.getenv('DB_PASSWORD', ''), connect_timeout=5)
        with conn.cursor() as cur:
            cur.execute(sql, params)
            result = ([d.name for d in cur.description], cur.fetchall()) if read else None
        conn.commit()
        return result
    except Exception:
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if conn is not None:
            conn.close()

def error(parent, exc):
    code = getattr(exc, 'pgcode', None) or ''
    if code in ERRORS:
        msg = ERRORS[code]
    elif code[:2] in ERRORS:
        msg = ERRORS[code[:2]]
    elif isinstance(exc, psycopg2.OperationalError):
        msg = 'Ошибка подключения'
    else:
        msg = str(exc)
    detail = getattr(getattr(exc, 'diag', None), 'message_primary', None)
    if detail and detail != msg: msg += '\n' + detail
    QMessageBox.critical(parent, 'Ошибка', msg)

class Main(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle('DDoS AI — эксперименты (ЛР5)')
        self.resize(450, 300)
        layout = QVBoxLayout(self)
        for title, action in [('Создать схему и таблицы', self.create), ('Добавить эксперимент', self.experiment), ('Добавить результат тестирования', self.run), ('Показать данные', self.show_data), ('Проверить ограничения БД', self.test), ('Изменить структуру (ALTER TABLE)', self.alter), ('Пользовательские типы', self.types_builder), ('Представления VIEW', self.views), ('Конструктор CTE', self.cte)]:
            b = QPushButton(title)
            b.clicked.connect(action)
            layout.addWidget(b)

    def create(self):
        try:
            query((Path(__file__).resolve().parent.parent / 'schema.sql').read_text(encoding='utf-8'))
            QMessageBox.information(self, 'Готово', 'Схема создана')
        except Exception as e:
            error(self, e)

    def form(self, title, fields, action):
        d = QDialog(self)
        d.setWindowTitle(title)
        layout = QFormLayout(d)
        inputs = []
        for label, default in fields:
            x = QLineEdit(default)
            inputs.append(x)
            layout.addRow(label, x)

        def save():
            try:
                values = []
                for x in inputs:
                    values.append(x.text().strip())
                action(values)
                QMessageBox.information(d, 'Готово', 'Данные сохранены')
                d.accept()
            except Exception as e:
                error(d, e)
        b = QPushButton('Добавить данные')
        b.clicked.connect(save)
        layout.addRow(b)
        d.exec()

    # Добавление эксперимента
    def experiment(self):
        self.form('Эксперимент', [('Название', ''), ('Модель', 'Random Forest'), ('Тип UDP/SYN/HTTP', 'UDP'), ('Признаки через запятую', 'packets, bytes'), ('Активен true/false', 'true'), ('Дата ГГГГ-ММ-ДД', '2026-11-27')], lambda v: query('INSERT INTO ddos_ai.experiments(name,model,attack,features,active,created) VALUES (%s,%s,%s::ddos_ai.attack_type,%s,%s::boolean,%s::date)', (v[0] or None, v[1] or None, v[2], [s.strip() for s in v[3].split(',') if s.strip()], v[4], v[5])))

    def run(self):
        self.form('Результат', [('ID эксперимента', '1'), ('Accuracy 0–1', '0.95'), ('F1 0–1', '0.93'), ('Длительность, сек', '10')], lambda v: query('INSERT INTO ddos_ai.runs(experiment_id,accuracy,f1_score,duration) VALUES (%s::int,%s::numeric,%s::numeric,%s::int)', tuple(v)))

    # Вывод таблицы с фильтрами
    def show_data(self):
        d = QDialog(self)
        d.setWindowTitle('Результаты')
        d.resize(1050, 500)
        layout = QVBoxLayout(d)
        f = QFormLayout()
        layout.addLayout(f)
        a = QLineEdit()
        date = QLineEdit()
        metric = QLineEdit('0')
        f.addRow('Тип атаки (пусто — все)', a)
        f.addRow('Дата от (ГГГГ-ММ-ДД)', date)
        f.addRow('Минимальная точность', metric)
        table = QTableWidget()
        layout.addWidget(table)

        def refresh():
            try:
                cols, rows = query("SELECT e.id AS experiment_id,e.name,e.model,e.attack,e.features,e.active,e.created,r.id AS run_id,r.accuracy,r.f1_score,r.duration,r.tested_at FROM ddos_ai.experiments e LEFT JOIN ddos_ai.runs r ON e.id=r.experiment_id WHERE (%s='' OR e.attack::text=%s) AND (%s='' OR r.tested_at::date >= NULLIF(%s,'')::date) AND (r.accuracy >= %s::numeric OR (r.id IS NULL AND %s::numeric=0)) ORDER BY e.id,r.id", (a.text(), a.text(), date.text(), date.text(), metric.text(), metric.text()), True)
                table.setColumnCount(len(cols))
                table.setHorizontalHeaderLabels(cols)
                table.setRowCount(len(rows))
                for i, row in enumerate(rows):
                    for j, val in enumerate(row):
                        table.setItem(i, j, QTableWidgetItem('' if val is None else str(val)))
                table.resizeColumnsToContents()
            except Exception as e:
                error(d, e)
        b = QPushButton('Применить фильтры')
        b.clicked.connect(refresh)
        layout.addWidget(b)
        for title, action in [('Расширенный SELECT', self.select_builder), ('Поиск по тексту', self.search_text), ('Строковые функции', self.strings), ('Мастер JOIN', self.join_builder), ('Фильтр по подзапросу', lambda: self.subquery_builder(d, table))]:
            button = QPushButton(title)
            button.clicked.connect(action)
            layout.addWidget(button)
        refresh()
        d.exec()

    def test(self):
        try:
            query('INSERT INTO ddos_ai.runs(experiment_id,accuracy,f1_score,duration) VALUES (%s,%s,%s,%s)', (-1, 0.9, 0.9, 10))
            QMessageBox.warning(self, 'Проверка', 'Запись принята: проверьте наличие ID -1')
        except Exception as e:
            error(self, e)
from extra import install
install(Main, query, error)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    w = Main()
    w.show()
    sys.exit(app.exec())
