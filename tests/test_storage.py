import sys, tempfile, unittest, sqlite3, csv
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from storage import InventoryRepository

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.repo=InventoryRepository(Path(self.temp.name)/'test.db')
        self.values=dict(inventory_no='IT-001',category='Ноутбук',model='Test',serial_no='S1',location='Склад',status='На складе',employee_id=None)
    def tearDown(self): self.repo.close(); self.temp.cleanup()
    def test_create_and_filter(self):
        self.repo.save_asset(self.values); self.assertEqual(len(self.repo.list_assets('IT-001','Ноутбук','На складе')),1); self.assertFalse(self.repo.list_assets(status='Списана'))
    def test_duplicate(self):
        self.repo.save_asset(self.values)
        with self.assertRaises(sqlite3.IntegrityError): self.repo.save_asset(self.values)
    def test_assignment(self):
        i=self.repo.save_asset(self.values); e=self.repo.add_employee('Test Employee','IT'); self.values.update(status='В эксплуатации',employee_id=e); self.repo.save_asset(self.values,i); self.assertEqual(self.repo.get(i)['employee_id'],e)
        with self.assertRaises(ValueError): self.repo.delete_asset(i)
    def test_validation(self):
        with self.assertRaises(ValueError): self.repo.save_asset(dict(self.values,model=''))
        i=self.repo.save_asset(self.values)
        with self.assertRaises(ValueError): self.repo.save_asset(dict(self.values,status='В эксплуатации'),i)
    def test_state(self):
        i=self.repo.save_asset(self.values); self.repo.save_asset(dict(self.values,status='В ремонте'),i)
        with self.assertRaises(ValueError): self.repo.save_asset(dict(self.values,status='В эксплуатации',employee_id=self.repo.add_employee('T','IT')),i)
        self.repo.save_asset(dict(self.values,status='Списана'),i)
        with self.assertRaises(ValueError): self.repo.save_asset(self.values,i)
    def test_delete_stock(self):
        i=self.repo.save_asset(self.values); self.repo.delete_asset(i); self.assertIsNone(self.repo.get(i))
    def test_report_export_backup(self):
        self.repo.seed_demo(); self.assertEqual(sum(self.repo.report().values()),8)
        out=Path(self.temp.name)/'report.csv'; self.repo.export_csv(out,self.repo.list_assets())
        with out.open(encoding='utf-8-sig') as file: self.assertEqual(len(list(csv.reader(file,delimiter=';'))),9)
        b=Path(self.temp.name)/'backup.db'; self.repo.backup(b); other=InventoryRepository(b)
        try: self.assertEqual(sum(other.report().values()),8)
        finally: other.close()

    def test_edit_employee_preserves_assignment_and_persists(self):
        self.repo.seed_demo()
        employee = next(e for e in self.repo.employees() if e['full_name'].startswith('Иванов'))
        employee_id = employee['id']
        before = [r['id'] for r in self.repo.list_assets() if r['employee_id'] == employee_id]
        self.repo.update_employee(employee_id, ' Иванов И. И. ', ' Сервис ')
        self.repo.close()
        self.repo = InventoryRepository(Path(self.temp.name)/'test.db')
        self.repo.seed_demo()
        self.assertEqual(self.repo.get_employee(employee_id)['department'], 'Сервис')
        rows = [r for r in self.repo.list_assets() if r['employee_id'] == employee_id]
        self.assertEqual([r['id'] for r in rows], before)
        self.assertTrue(all(r['employee_name'] == 'Иванов И. И.' for r in rows))
        self.assertEqual(len(self.repo.employees()), 3)

    def test_edit_employee_validation(self):
        employee_id = self.repo.add_employee('Test A','IT')
        self.repo.add_employee('Test B','IT')
        for args in [(employee_id,' ','IT'), (employee_id,'Test A',''), (employee_id,'Test B','IT'), (999,'Unknown','IT')]:
            with self.assertRaises(ValueError):
                self.repo.update_employee(*args)
        self.assertEqual(self.repo.get_employee(employee_id)['full_name'], 'Test A')
        self.assertEqual(self.repo.get_employee(employee_id)['department'], 'IT')

if __name__=='__main__': unittest.main()
