"""SQLite storage for the desktop inventory project."""
import csv
import sqlite3
from pathlib import Path

STATUSES = ('На складе', 'В эксплуатации', 'В ремонте', 'Списана')
CATEGORIES = ('Системный блок', 'Монитор', 'Ноутбук', 'Оргтехника', 'Другое')
TRANSITIONS = {
    'На складе': ('В эксплуатации', 'В ремонте', 'Списана'),
    'В эксплуатации': ('На складе', 'В ремонте', 'Списана'),
    'В ремонте': ('На складе', 'Списана'),
    'Списана': (),
}
FIELDS = ('inventory_no', 'category', 'model', 'serial_no', 'location', 'status', 'employee_id')

class InventoryRepository:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute('PRAGMA foreign_keys=ON')
        self.connection.executescript('''
        CREATE TABLE IF NOT EXISTS employee (
            id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, department TEXT NOT NULL,
            UNIQUE(full_name, department));
        CREATE TABLE IF NOT EXISTS asset (
            id INTEGER PRIMARY KEY,
            inventory_no TEXT NOT NULL COLLATE NOCASE UNIQUE,
            category TEXT NOT NULL CHECK(category IN ('Системный блок','Монитор','Ноутбук','Оргтехника','Другое')),
            model TEXT NOT NULL, serial_no TEXT NOT NULL DEFAULT '', location TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('На складе','В эксплуатации','В ремонте','Списана')),
            employee_id INTEGER REFERENCES employee(id) ON DELETE RESTRICT,
            CHECK((status='В эксплуатации' AND employee_id IS NOT NULL) OR
                  (status<>'В эксплуатации' AND employee_id IS NULL)));
        ''')
        self.connection.commit()

    def close(self):
        self.connection.close()

    def employees(self):
        return self.connection.execute('SELECT * FROM employee ORDER BY full_name, department').fetchall()

    def add_employee(self, full_name, department):
        full_name, department = full_name.strip(), department.strip()
        if not full_name or not department:
            raise ValueError('Укажите ФИО и подразделение.')
        with self.connection:
            return self.connection.execute('INSERT INTO employee(full_name,department) VALUES (?,?)', (full_name, department)).lastrowid

    def get_employee(self, employee_id):
        return self.connection.execute('SELECT * FROM employee WHERE id=?', (employee_id,)).fetchone()

    def update_employee(self, employee_id, full_name, department):
        full_name, department = full_name.strip(), department.strip()
        if not full_name or not department:
            raise ValueError('Укажите ФИО и подразделение.')
        try:
            with self.connection:
                cursor = self.connection.execute(
                    'UPDATE employee SET full_name=?, department=? WHERE id=?',
                    (full_name, department, employee_id))
                if cursor.rowcount != 1:
                    raise ValueError('Сотрудник не найден.')
        except sqlite3.IntegrityError as exc:
            raise ValueError('Сотрудник с таким ФИО и подразделением уже существует.') from exc
        return employee_id

    def get(self, asset_id):
        return self.connection.execute('SELECT * FROM asset WHERE id=?', (asset_id,)).fetchone()

    def list_assets(self, query='', category='', status=''):
        pattern = '%' + query.strip() + '%'
        return self.connection.execute('''SELECT a.*, COALESCE(e.full_name, '') AS employee_name
            FROM asset a LEFT JOIN employee e ON e.id=a.employee_id
            WHERE (a.inventory_no LIKE ? OR a.model LIKE ? OR a.serial_no LIKE ? OR a.location LIKE ? OR e.full_name LIKE ?)
            AND (?='' OR a.category=?) AND (?='' OR a.status=?) ORDER BY a.inventory_no''',
            (pattern, pattern, pattern, pattern, pattern, category, category, status, status)).fetchall()

    def save_asset(self, values, asset_id=None):
        data = {k: (values.get(k) or '').strip() for k in FIELDS[:-1]}
        data['employee_id'] = values.get('employee_id') or None
        if not all(data[k] for k in ('inventory_no','model','location')):
            raise ValueError('Обязательные поля: инвентарный номер, модель, местоположение.')
        if data['category'] not in CATEGORIES or data['status'] not in STATUSES:
            raise ValueError('Выберите категорию и статус из списка.')
        if (data['status'] == 'В эксплуатации') != (data['employee_id'] is not None):
            raise ValueError('Сотрудник обязателен только для статуса «В эксплуатации».')
        if asset_id is None and data['status'] != 'На складе':
            raise ValueError('Новая техника регистрируется со статусом «На складе».')
        if asset_id is not None:
            old = self.get(asset_id)
            if old is None:
                raise ValueError('Запись не найдена.')
            if old['status']=='Списана':
                raise ValueError('Списанная техника недоступна для изменения.')
            if data['status'] != old['status'] and data['status'] not in TRANSITIONS[old['status']]:
                raise ValueError('Недопустимый переход состояния.')
        with self.connection:
            params = tuple(data[k] for k in FIELDS)
            if asset_id is None:
                return self.connection.execute('INSERT INTO asset('+','.join(FIELDS)+') VALUES (?,?,?,?,?,?,?)', params).lastrowid
            self.connection.execute('UPDATE asset SET '+','.join(k+'=?' for k in FIELDS)+' WHERE id=?', params+(asset_id,))
        return asset_id

    def delete_asset(self, asset_id):
        row = self.get(asset_id)
        if row is None or row['status'] != 'На складе' or row['employee_id'] is not None:
            raise ValueError('Удаление возможно только для незакрепленной техники на складе.')
        with self.connection:
            self.connection.execute('DELETE FROM asset WHERE id=?', (asset_id,))

    def report(self):
        counts = {status: 0 for status in STATUSES}
        counts.update({r[0]:r[1] for r in self.connection.execute('SELECT status,COUNT(*) FROM asset GROUP BY status')})
        return counts

    def export_csv(self, path, rows):
        with open(path, 'w', newline='', encoding='utf-8-sig') as file:
            writer = csv.writer(file, delimiter=';')
            writer.writerow(('Инвентарный номер','Категория','Модель','Серийный номер','Местоположение','Статус','Сотрудник'))
            for row in rows:
                # Avoid formula injection when opening CSV in spreadsheet software.
                vals = [str(row[k] or '') for k in (*FIELDS[:-1], 'employee_name')]
                writer.writerow(["'"+v if v.lstrip().startswith(('=','+','-','@')) else v for v in vals])

    def backup(self, path):
        if Path(path).resolve() == Path(self.connection.execute('PRAGMA database_list').fetchone()[2]).resolve():
            raise ValueError('Выберите другой файл для резервной копии.')
        target = sqlite3.connect(path)
        try:
            self.connection.backup(target)
        finally:
            target.close()

    def seed_demo(self):
        # Explicit demo mode, never inserts into an existing populated asset table.
        if self.connection.execute('SELECT COUNT(*) FROM asset').fetchone()[0]:
            return
        names = [('Иванов И. И. (демо)', 'ИТ-отдел'), ('Петрова М. А. (демо)', 'Бухгалтерия'), ('Сидоров А. В. (демо)', 'Отдел продаж')]
        for name, dep in names:
            self.connection.execute('INSERT OR IGNORE INTO employee(full_name,department) VALUES (?,?)', (name,dep))
        self.connection.commit()
        ids = {e['full_name']: e['id'] for e in self.employees()}
        samples = [
          ('IT-001','Ноутбук','Lenovo ThinkPad E14','DEMO-001','Каб. 204','В эксплуатации',ids[names[0][0]]),
          ('IT-002','Монитор','Dell P2422H','DEMO-002','Каб. 204','В эксплуатации',ids[names[0][0]]),
          ('IT-003','Системный блок','Office PC','DEMO-003','Склад','На складе',None),
          ('IT-004','Оргтехника','HP LaserJet Pro','DEMO-004','Каб. 105','В эксплуатации',ids[names[1][0]]),
          ('IT-005','Ноутбук','ASUS ExpertBook','DEMO-005','Сервис','В ремонте',None),
          ('IT-006','Монитор','AOC 24B2XH','DEMO-006','Склад','На складе',None),
          ('IT-007','Системный блок','Workstation A','DEMO-007','Архив','Списана',None),
          ('IT-008','Ноутбук','Acer Aspire 5','DEMO-008','Каб. 301','В эксплуатации',ids[names[2][0]])]
        for number,cat,model,serial,loc,status,employee in samples:
            data=dict(zip(FIELDS,(number,cat,model,serial,loc,'На складе',None)))
            asset_id=self.save_asset(data)
            if status!='На складе':
                data.update(status=status,employee_id=employee)
                self.save_asset(data,asset_id)
