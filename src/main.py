"""Native desktop interface. Run: python src/main.py --demo"""
import argparse
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from storage import InventoryRepository, STATUSES, CATEGORIES, TRANSITIONS, FIELDS

ROOT = Path(__file__).resolve().parents[1]

class AssetDialog(tk.Toplevel):
    def __init__(self, app, asset=None):
        super().__init__(app.root)
        self.app, self.asset = app, asset
        self.title('Карточка техники — '+('редактирование' if asset else 'новая запись'))
        self.geometry('560x485'); self.resizable(False,False)
        self.transient(app.root); self.grab_set()
        self.columnconfigure(1, weight=1)
        labels = ('Инвентарный номер *','Категория *','Модель *','Серийный номер','Местоположение *','Статус *','Сотрудник')
        self.vars={k:tk.StringVar() for k in FIELDS}
        self.employee_map={'— не назначен —':None}
        self.employee_map.update({f"{r['full_name']} | {r['department']}":r['id'] for r in app.repo.employees()})
        for i,(key,label) in enumerate(zip(FIELDS,labels)):
            ttk.Label(self,text=label).grid(row=i,column=0,sticky='w',padx=(20,12),pady=12)
            if key=='category':
                widget=ttk.Combobox(self,textvariable=self.vars[key],values=CATEGORIES,state='readonly')
            elif key=='status':
                states=(asset['status'], *TRANSITIONS[asset['status']]) if asset else ('На складе',)
                widget=ttk.Combobox(self,textvariable=self.vars[key],values=states,state='readonly')
                widget.bind('<<ComboboxSelected>>', self.status_changed)
            elif key=='employee_id':
                widget=ttk.Combobox(self,textvariable=self.vars[key],values=list(self.employee_map),state='readonly')
                self.employee_box=widget
            else:
                widget=ttk.Entry(self,textvariable=self.vars[key])
            widget.grid(row=i,column=1,sticky='ew',padx=(0,20),pady=8)
            if asset and key!='employee_id': self.vars[key].set(asset[key])
        if not asset:
            self.vars['category'].set(CATEGORIES[0]); self.vars['status'].set('На складе')
        employee=asset['employee_id'] if asset else None
        self.vars['employee_id'].set(next((k for k,v in self.employee_map.items() if v==employee),'— не назначен —'))
        self.status_changed()
        ttk.Label(self,text='* обязательные поля. Сотрудник назначается при выдаче техники.',wraplength=510).grid(row=7,column=0,columnspan=2,sticky='w',padx=20,pady=(5,10))
        actions=ttk.Frame(self); actions.grid(row=8,column=0,columnspan=2,sticky='e',padx=20,pady=8)
        ttk.Button(actions,text='Отмена',command=self.destroy).pack(side='left',padx=5)
        ttk.Button(actions,text='Сохранить',command=self.save).pack(side='left',padx=5)
    def status_changed(self,event=None):
        active=self.vars['status'].get()=='В эксплуатации'
        if not active: self.vars['employee_id'].set('— не назначен —')
        self.employee_box.configure(state='readonly' if active else 'disabled')
    def save(self):
        values={k:v.get() for k,v in self.vars.items()}
        values['employee_id']=self.employee_map.get(values['employee_id'])
        try:
            self.app.repo.save_asset(values,self.asset['id'] if self.asset else None)
        except (ValueError,sqlite3.Error) as exc:
            messagebox.showerror('Не удалось сохранить', str(exc),parent=self); return
        self.destroy(); self.app.refresh()

class EmployeeDialog(tk.Toplevel):
    def __init__(self, app, employee):
        super().__init__(app.root)
        self.app, self.employee_id = app, employee['id']
        self.title('Карточка сотрудника — редактирование')
        self.transient(app.root)
        self.resizable(False, False)
        self.columnconfigure(1, weight=1)
        self.name = tk.StringVar(value=employee['full_name'])
        self.department = tk.StringVar(value=employee['department'])
        for i, (label, var) in enumerate((('ФИО *', self.name), ('Подразделение *', self.department))):
            ttk.Label(self, text=label).grid(row=i, column=0, sticky='w', padx=(20,12), pady=12)
            entry = ttk.Entry(self, textvariable=var, width=38)
            entry.grid(row=i, column=1, sticky='ew', padx=(0,20), pady=12)
            if i == 0:
                self.name_entry = entry
        ttk.Label(self, text='Закреплённая техника останется за этим сотрудником.', wraplength=450).grid(row=2, column=0, columnspan=2, sticky='w', padx=20, pady=8)
        actions = ttk.Frame(self)
        actions.grid(row=3, column=0, columnspan=2, sticky='e', padx=20, pady=(8,16))
        ttk.Button(actions, text='Отмена', command=self.destroy).pack(side='left', padx=5)
        ttk.Button(actions, text='Сохранить', command=self.save).pack(side='left', padx=5)
        self.bind('<Return>', lambda e: self.save())
        self.bind('<Escape>', lambda e: self.destroy())
        self.wait_visibility()
        self.grab_set()
        self.name_entry.focus_set()
        self.name_entry.selection_range(0, 'end')

    def save(self):
        try:
            self.app.repo.update_employee(self.employee_id, self.name.get(), self.department.get())
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror('Не удалось сохранить', str(exc), parent=self)
            return
        self.destroy()
        self.app.refresh()
        iid = str(self.employee_id)
        self.app.staff_tree.selection_set(iid)
        self.app.staff_tree.focus(iid)
        self.app.staff_tree.see(iid)

class InventoryApp:
    def __init__(self, root, repo):
        self.root,self.repo=root,repo
        root.title('IT Asset — учёт компьютерной техники'); root.geometry('1200x720'); root.minsize(1000,620)
        style=ttk.Style(root)
        if 'clam' in style.theme_names(): style.theme_use('clam')
        style.configure('Treeview',rowheight=30,font=('Arial',10)); style.configure('Treeview.Heading',font=('Arial',10,'bold'))
        style.configure('TButton',padding=(9,6)); style.configure('TNotebook.Tab',padding=(18,9))
        header=tk.Frame(root,bg='#26394b',height=76); header.pack(fill='x'); header.pack_propagate(False)
        tk.Label(header,text='IT Asset',font=('Arial',22,'bold'),bg='#26394b',fg='white').pack(anchor='w',padx=22,pady=(9,0))
        tk.Label(header,text='Автоматизированное рабочее место ответственного за учёт техники',font=('Arial',10),bg='#26394b',fg='#d6e0e9').pack(anchor='w',padx=24)
        self.notebook=ttk.Notebook(root); self.notebook.pack(fill='both',expand=True,padx=16,pady=14)
        self.inventory=ttk.Frame(self.notebook,padding=14); self.staff=ttk.Frame(self.notebook,padding=14); self.reports=ttk.Frame(self.notebook,padding=14)
        for f,t in [(self.inventory,'Инвентаризация'),(self.staff,'Сотрудники'),(self.reports,'Отчёты')]: self.notebook.add(f,text=t)
        self.build_inventory(); self.build_staff(); self.build_reports()
        self.footer=tk.StringVar(); ttk.Label(root,textvariable=self.footer,relief='sunken',anchor='w',padding=6).pack(fill='x',side='bottom')
        root.protocol('WM_DELETE_WINDOW',self.close); self.refresh()
    def tree(self,parent,cols,headings,widths):
        frame=ttk.Frame(parent); frame.pack(fill='both',expand=True,pady=(10,0))
        tree=ttk.Treeview(frame,columns=cols,show='headings',selectmode='browse')
        for c,h,w in zip(cols,headings,widths): tree.heading(c,text=h); tree.column(c,width=w,minwidth=60,anchor='w')
        scrollbar=ttk.Scrollbar(frame,orient='vertical',command=tree.yview); tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side='left',fill='both',expand=True); scrollbar.pack(side='right',fill='y')
        tree.tag_configure('alt',background='#edf2f6'); return tree
    def build_inventory(self):
        p=self.inventory; ttk.Label(p,text='Реестр оборудования',font=('Arial',16,'bold')).pack(anchor='w')
        filters=ttk.Frame(p); filters.pack(fill='x',pady=(12,0)); self.query=tk.StringVar(); self.category=tk.StringVar(value='Все'); self.status=tk.StringVar(value='Все')
        ttk.Label(filters,text='Поиск:').pack(side='left'); entry=ttk.Entry(filters,textvariable=self.query,width=25); entry.pack(side='left',padx=6); entry.bind('<Return>',lambda e:self.refresh())
        for label,var,opts in [('Категория:',self.category,CATEGORIES),('Статус:',self.status,STATUSES)]:
            ttk.Label(filters,text=label).pack(side='left',padx=(10,3)); combo=ttk.Combobox(filters,textvariable=var,values=('Все',*opts),width=17,state='readonly'); combo.pack(side='left'); combo.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        ttk.Button(filters,text='Найти',command=self.refresh).pack(side='left',padx=6); ttk.Button(filters,text='Сбросить',command=self.reset).pack(side='left')
        buttons=ttk.Frame(p); buttons.pack(fill='x',pady=(12,0))
        for label,cmd in [('Добавить',lambda:AssetDialog(self)),('Редактировать',self.edit),('Удалить',self.delete),('Экспорт CSV',self.export)]: ttk.Button(buttons,text=label,command=cmd).pack(side='left',padx=(0,8))
        self.asset_tree=self.tree(p,('no','cat','model','serial','loc','status','employee'),('Инв. номер','Категория','Модель','Серийный №','Место','Статус','Сотрудник'),(85,125,155,100,100,135,180))
        self.asset_tree.bind('<Double-1>',lambda e:self.edit())
    def build_staff(self):
        p=self.staff; ttk.Label(p,text='Справочник сотрудников',font=('Arial',16,'bold')).pack(anchor='w')
        f=ttk.Frame(p); f.pack(fill='x',pady=12); self.name=tk.StringVar(); self.department=tk.StringVar()
        for label,var in [('ФИО:',self.name),('Подразделение:',self.department)]: ttk.Label(f,text=label).pack(side='left',padx=5); ttk.Entry(f,textvariable=var,width=27).pack(side='left')
        ttk.Button(f,text='Добавить сотрудника',command=self.add_employee).pack(side='left',padx=12)
        actions = ttk.Frame(p); actions.pack(fill='x')
        ttk.Button(actions,text='Редактировать сотрудника',command=self.edit_employee).pack(side='left',padx=(0,12))
        ttk.Label(actions,text='Выберите строку или дважды щёлкните по сотруднику.').pack(side='left')
        self.staff_tree=self.tree(p,('name','department'),('ФИО','Подразделение'),(390,300))
        self.staff_tree.bind('<Double-1>', self.edit_employee_double_click)
        self.staff_tree.bind('<Return>', lambda e: self.edit_employee())
    def build_reports(self):
        p=self.reports; ttk.Label(p,text='Сводный отчёт по состоянию техники',font=('Arial',16,'bold')).pack(anchor='w')
        ttk.Label(p,text='Количество единиц по всему реестру, независимо от фильтров.').pack(anchor='w',pady=8)
        f=ttk.Frame(p); f.pack(fill='x',pady=8)
        self.count_vars={}
        for i,status in enumerate(STATUSES):
            frame=ttk.LabelFrame(f,text=status,padding=16); frame.grid(row=0,column=i,sticky='nsew',padx=5); f.columnconfigure(i,weight=1)
            var=tk.StringVar(); self.count_vars[status]=var; ttk.Label(frame,textvariable=var,font=('Arial',24,'bold')).pack()
        self.total=tk.StringVar(); ttk.Label(p,textvariable=self.total,font=('Arial',13,'bold')).pack(anchor='w',pady=15)
        ttk.Button(p,text='Экспорт всего реестра CSV',command=lambda:self.export(all_rows=True)).pack(anchor='w',pady=5)
        ttk.Button(p,text='Создать резервную копию БД',command=self.backup).pack(anchor='w',pady=5)
    def reset(self):
        self.query.set(''); self.category.set('Все'); self.status.set('Все'); self.refresh()
    def filtered(self):
        return self.repo.list_assets(self.query.get(), '' if self.category.get()=='Все' else self.category.get(), '' if self.status.get()=='Все' else self.status.get())
    def refresh(self):
        for tree in (self.asset_tree,self.staff_tree): tree.delete(*tree.get_children())
        rows=self.filtered()
        for i,r in enumerate(rows): self.asset_tree.insert('', 'end',iid=str(r['id']),values=tuple(r[k] for k in (*FIELDS[:-1],'employee_name')),tags=('alt',) if i%2 else ())
        for i,r in enumerate(self.repo.employees()): self.staff_tree.insert('','end',iid=str(r['id']),values=(r['full_name'],r['department']),tags=('alt',) if i%2 else ())
        counts=self.repo.report()
        for status,n in counts.items(): self.count_vars[status].set(str(n))
        self.total.set(f'Всего единиц техники: {sum(counts.values())}'); self.footer.set(f'Показано записей: {len(rows)} из {sum(counts.values())} | Локальная база SQLite')
    def selected(self):
        s=self.asset_tree.selection()
        if not s: messagebox.showinfo('Выбор записи','Выберите строку в реестре.'); return None
        return int(s[0])
    def edit(self):
        id_=self.selected()
        if id_ is not None:
            r=self.repo.get(id_)
            if r['status']=='Списана': messagebox.showinfo('Карточка техники','Списанная техника не редактируется.'); return
            AssetDialog(self,r)
    def delete(self):
        id_=self.selected()
        if id_ is not None and messagebox.askyesno('Удаление','Удалить выбранную запись?'):
            try: self.repo.delete_asset(id_); self.refresh()
            except (ValueError,sqlite3.Error) as e: messagebox.showerror('Ошибка',str(e))
    def add_employee(self):
        try: self.repo.add_employee(self.name.get(),self.department.get()); self.name.set(''); self.department.set(''); self.refresh()
        except (ValueError,sqlite3.Error) as e: messagebox.showerror('Ошибка',str(e))
    def edit_employee_double_click(self, event):
        row = self.staff_tree.identify_row(event.y)
        if row and self.staff_tree.identify_region(event.x, event.y) in ('cell', 'tree'):
            self.staff_tree.selection_set(row)
            self.edit_employee()

    def edit_employee(self):
        selection = self.staff_tree.selection()
        if not selection:
            messagebox.showinfo('Выбор сотрудника', 'Выберите строку в справочнике.', parent=self.root)
            return
        employee = self.repo.get_employee(int(selection[0]))
        if employee is None:
            self.refresh()
            messagebox.showerror('Ошибка', 'Сотрудник не найден.', parent=self.root)
            return
        EmployeeDialog(self, employee)

    def export(self,all_rows=False):
        path=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')],initialfile='inventory.csv')
        if path:
            try: self.repo.export_csv(path,self.repo.list_assets() if all_rows else self.filtered()); messagebox.showinfo('Экспорт','Файл сохранён.')
            except OSError as e: messagebox.showerror('Ошибка',str(e))
    def backup(self):
        path=filedialog.asksaveasfilename(defaultextension='.db',filetypes=[('SQLite','*.db')],initialfile='inventory_backup.db')
        if path:
            try: self.repo.backup(path); messagebox.showinfo('Резервная копия','Копия сохранена.')
            except (ValueError,sqlite3.Error,OSError) as e: messagebox.showerror('Ошибка',str(e))
    def close(self): self.repo.close(); self.root.destroy()

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--demo',action='store_true'); args=parser.parse_args()
    repo=InventoryRepository(ROOT/'data'/('demo.db' if args.demo else 'inventory.db'))
    if args.demo: repo.seed_demo()
    root=tk.Tk(); InventoryApp(root,repo); root.mainloop()

if __name__=='__main__': main()
