import tkinter as tk
from tkinter import ttk
import threading
import json
from db_manager import DatabaseManager


# ГОЛОВНИЙ КЛАС ДОДАТКУ
class GradebookApp:
    def __init__(self, root):
        # збереження посилання на кореневе вікно
        self.root = root
        # встановлення заголовка вікна
        self.root.title("Gradebook Transaction & OLAP")
        # розширено початковий розмір вікна для вільного розміщення елементів
        self.root.geometry("1050x720")
        # виклик методу побудови графічного інтерфейсу
        self.setup_ui()

    # НАЛАШТУВАННЯ ІНТЕРФЕЙСУ
    def setup_ui(self):
        # ВЕРХНЯ ІНФОРМАЦІЙНА ПАНЕЛЬ СТАТУСУ ПІДКЛЮЧЕНЬ
        header_frame = tk.Frame(self.root, bg="#1e242b")
        header_frame.pack(fill='x', side='top')

        # назва демонстраційного застосунку
        lbl_title = tk.Label(
            header_frame,
            text="Gradebook System",
            bg="#1e242b",
            fg="#ffffff",
            font=("Segoe UI", 12, "bold")
        )
        lbl_title.pack(anchor='w', padx=12, pady=(8, 2))

        # текстова плашка статусу підключень на всю ширину вікна
        self.lbl_conn_status = tk.Label(
            header_frame,
            text="Перевірка підключень...",
            bg="#1e242b",
            fg="#4af626",
            font=("Consolas", 9, "bold"),
            anchor='w',
            justify='left'
        )
        self.lbl_conn_status.pack(fill='x', padx=12, pady=(0, 8))
        # запуск перевірки активних підключень
        self.refresh_connection_banner()

        # КОНТЕЙНЕР ВКЛАДОК ЗАСТОСУНКУ
        notebook = ttk.Notebook(self.root)
        notebook.pack(expand=True, fill='both')

        # вкладка транзакційних операцій PostgreSQL
        self.tab_transactions = ttk.Frame(notebook)
        notebook.add(self.tab_transactions, text='Транзакції (PostgreSQL)')
        self.build_transaction_tab()

        # вкладка історії виставлених оцінок PostgreSQL
        self.tab_history = ttk.Frame(notebook)
        notebook.add(self.tab_history, text='Історія оцінок (PostgreSQL)')
        self.build_history_tab()

        # вкладка документів курсів MongoDB
        self.tab_mongo = ttk.Frame(notebook)
        notebook.add(self.tab_mongo, text='Курси (MongoDB)')
        self.build_mongo_tab()

        # вкладка аналітичного контуру ClickHouse
        self.tab_olap = ttk.Frame(notebook)
        notebook.add(self.tab_olap, text='OLAP')
        self.build_olap_tab()

    # ОНОВЛЕННЯ ПЛАШКИ СТАТУСУ ПІДКЛЮЧЕНЬ ДО СУБД
    def refresh_connection_banner(self):
        # фонова функція перевірки з'єднань
        def check():
            status_text = DatabaseManager.get_connections_status()
            self.root.after(0, lambda: self.lbl_conn_status.config(text=status_text))

        # запуск перевірки в окремому потоці, щоб не блокувати вікно
        threading.Thread(target=check, daemon=True).start()

    # ПОБУДОВА ВКЛАДКИ ТРАНЗАКЦІЙ
    def build_transaction_tab(self):
        frame_inputs = ttk.LabelFrame(self.tab_transactions, text="Створення оцінки (Паралельний запуск)")
        frame_inputs.pack(fill='x', padx=10, pady=10)

        # ОТРИМАННЯ ДОВІДНИКІВ З БАЗИ
        courses = DatabaseManager.get_courses()
        self.course_map = {name: cid for cid, name in courses}
        course_names = list(self.course_map.keys())

        grades = DatabaseManager.get_grades()
        self.grade_map = {str(val): gid for gid, val in grades}
        grade_values = list(self.grade_map.keys())

        # ВВЕДЕННЯ ID ЗАЛІКОВКИ
        ttk.Label(frame_inputs, text="ID Заліковки:").grid(row=0, column=0, padx=5, pady=5)
        self.ent_gradebook = ttk.Entry(frame_inputs, width=15)
        self.ent_gradebook.insert(0, "1")
        self.ent_gradebook.grid(row=0, column=1, padx=5, pady=5)

        # ПОТІК 1: КУРС ТА ОЦІНКА
        ttk.Label(frame_inputs, text="Курс 1:").grid(row=1, column=0, padx=5, pady=5)
        self.cb_course1 = ttk.Combobox(frame_inputs, values=course_names, width=17, state="readonly")
        if course_names:
            self.cb_course1.set(course_names[0])
        self.cb_course1.grid(row=1, column=1, padx=5, pady=5)

        ttk.Label(frame_inputs, text="Оцінка 1 (Бали):").grid(row=1, column=2, padx=5, pady=5)
        self.cb_grade1 = ttk.Combobox(frame_inputs, values=grade_values, width=12, state="readonly")
        if grade_values:
            self.cb_grade1.set("80")
        self.cb_grade1.grid(row=1, column=3, padx=5, pady=5)

        # ПОТІК 2: КУРС ТА ОЦІНКА
        ttk.Label(frame_inputs, text="Курс 2:").grid(row=2, column=0, padx=5, pady=5)
        self.cb_course2 = ttk.Combobox(frame_inputs, values=course_names, width=17, state="readonly")
        # якщо в базі є хоча б два курси, для другого потоку обираємо другий курс за замовчуванням
        if len(course_names) > 1:
            self.cb_course2.set(course_names[1])
        elif course_names:
            self.cb_course2.set(course_names[0])
        self.cb_course2.grid(row=2, column=1, padx=5, pady=5)

        ttk.Label(frame_inputs, text="Оцінка 2 (Бали):").grid(row=2, column=2, padx=5, pady=5)
        self.cb_grade2 = ttk.Combobox(frame_inputs, values=grade_values, width=12, state="readonly")
        if grade_values:
            self.cb_grade2.set("90")
        self.cb_grade2.grid(row=2, column=3, padx=5, pady=5)

        # ПЕРЕМИКАЧ БЛОКУВАННЯ
        self.use_lock_var = tk.BooleanVar(value=False)
        chk_lock = ttk.Checkbutton(
            frame_inputs,
            text="Застосувати SELECT ... FOR UPDATE",
            variable=self.use_lock_var
        )
        chk_lock.grid(row=3, column=0, columnspan=2, padx=5, pady=10)

        # КНОПКА ЗАПУСКУ
        btn_run = ttk.Button(frame_inputs, text="Запустити 2 потоки", command=self.run_parallel_transactions)
        btn_run.grid(row=3, column=2, columnspan=2, padx=5, pady=10)

        # ВІДЖЕТ ЖУРНАЛУ
        frame_log = ttk.LabelFrame(self.tab_transactions, text="Журнал операцій")
        frame_log.pack(fill='both', expand=True, padx=10, pady=5)

        self.text_log = tk.Text(frame_log, bg="#1e1e1e", fg="#4af626", font=("Consolas", 10), state='disabled')
        self.text_log.pack(fill='both', expand=True, padx=5, pady=5)

    # ПОБУДОВА ВКЛАДКИ ІСТОРІЇ ОЦІНОК
    def build_history_tab(self):
        btn_frame = ttk.Frame(self.tab_history)
        btn_frame.pack(fill='x', padx=10, pady=5)

        btn_refresh = ttk.Button(btn_frame, text="Оновити таблицю", command=self.load_history_data)
        btn_refresh.pack(side='right')

        # ТАБЛИЦЯ ВИВОДУ ДАНИХ
        columns = ("id", "student", "course", "grade", "date")
        self.tree = ttk.Treeview(self.tab_history, columns=columns, show="headings")

        self.tree.heading("id", text="ID запису")
        self.tree.heading("student", text="Студент")
        self.tree.heading("course", text="Курс")
        self.tree.heading("grade", text="Оцінка")
        self.tree.heading("date", text="Дата та час")

        self.tree.column("id", width=80, anchor="center")
        self.tree.column("student", width=150)
        self.tree.column("course", width=200)
        self.tree.column("grade", width=80, anchor="center")
        self.tree.column("date", width=150, anchor="center")

        self.tree.pack(fill='both', expand=True, padx=10, pady=5)

    # ПОБУДОВА ВКЛАДКИ MONGODB
    def build_mongo_tab(self):
        btn_frame = ttk.Frame(self.tab_mongo)
        btn_frame.pack(fill='x', padx=10, pady=5)

        btn_refresh = ttk.Button(btn_frame, text="Оновити документи з БД", command=self.load_mongo_data)
        btn_refresh.pack(side='right')

        self.text_mongo = tk.Text(self.tab_mongo, bg="#1e1e1e", fg="#d4d4d4", font=("Consolas", 10))
        self.text_mongo.pack(fill='both', expand=True, padx=10, pady=5)

        self.load_mongo_data()

    # ПОБУДОВА ВКЛАДКИ АНАЛІТИЧНОГО КОНТУРУ OLAP
    def build_olap_tab(self):
        # заголовок вкладки з підписом приналежності до аналітичного контуру
        lbl_olap_header = ttk.Label(
            self.tab_olap,
            text="Аналітичний контур — ClickHouse та схема зірка",
            font=("Segoe UI", 12, "bold")
        )
        lbl_olap_header.pack(anchor='w', padx=10, pady=(10, 5))

        # ПАНЕЛЬ ПАРАМЕТРІВ ГЕНЕРАЦІЇ ТА КНОПОК КЕРУВАННЯ
        frame_controls = ttk.LabelFrame(self.tab_olap, text="Керування генерацією даних, ETL та порівнянням")
        frame_controls.pack(fill='x', padx=10, pady=5)

        # поле введення кількості рядків для генерації з клавіатури
        ttk.Label(frame_controls, text="Кількість рядків:").grid(row=0, column=0, padx=5, pady=8, sticky='w')
        self.ent_olap_rows = ttk.Entry(frame_controls, width=10)
        self.ent_olap_rows.insert(0, "500010")
        self.ent_olap_rows.grid(row=0, column=1, padx=5, pady=8)

        # поле введення розміру пакета з клавіатури
        ttk.Label(frame_controls, text="Розмір пакета:").grid(row=0, column=2, padx=5, pady=8, sticky='w')
        self.ent_olap_batch = ttk.Entry(frame_controls, width=10)
        self.ent_olap_batch.insert(0, "10000")
        self.ent_olap_batch.grid(row=0, column=3, padx=5, pady=8)

        # кнопки запуску етапів лабораторної роботи
        btn_gen = ttk.Button(frame_controls, text="1. Згенерувати у PostgreSQL", command=self.handle_olap_generate)
        btn_gen.grid(row=0, column=4, padx=6, pady=8)

        btn_etl = ttk.Button(frame_controls, text="2. Виконати ETL у ClickHouse", command=self.handle_olap_etl)
        btn_etl.grid(row=0, column=5, padx=6, pady=8)

        btn_bench = ttk.Button(frame_controls, text="3. Порівняти СУБД", command=self.handle_olap_benchmark)
        btn_bench.grid(row=0, column=6, padx=6, pady=8)

        # ПАНЕЛЬ ОКРЕМИХ ПОЛІВ ДЛЯ ВІДОБРАЖЕННЯ МЕТРИК
        frame_metrics = ttk.Frame(self.tab_olap)
        frame_metrics.pack(fill='x', padx=10, pady=5)

        # змінні для динамічного оновлення значень у полях метрик
        self.var_gen_rows = tk.StringVar(value="-")
        self.var_pg_time = tk.StringVar(value="-")
        self.var_ch_time = tk.StringVar(value="-")
        self.var_pg_bytes = tk.StringVar(value="-")
        self.var_ch_bytes = tk.StringVar(value="-")
        self.var_speedup = tk.StringVar(value="-")

        # опис карток показників
        metric_specs = [
            ("Згенеровано рядків", self.var_gen_rows),
            ("Час PostgreSQL, мс", self.var_pg_time),
            ("Час ClickHouse, мс", self.var_ch_time),
            ("Прочитано PG, байт", self.var_pg_bytes),
            ("Прочитано CH, байт", self.var_ch_bytes),
            ("Прискорення (PG/CH)", self.var_speedup),
        ]

        # створення візуальних блоків для кожного показника
        for idx, (title, tk_var) in enumerate(metric_specs):
            card = ttk.LabelFrame(frame_metrics, text=title)
            card.grid(row=0, column=idx, padx=4, pady=4, sticky="nsew")
            frame_metrics.columnconfigure(idx, weight=1)
            lbl_val = ttk.Label(card, textvariable=tk_var, font=("Consolas", 11, "bold"), anchor="center")
            lbl_val.pack(fill='x', padx=6, pady=8)

        # КОНСОЛЬ ЛОГУВАННЯ ОПЕРАЦІЙ АНАЛІТИЧНОГО КОНТУРУ
        frame_olap_log = ttk.LabelFrame(self.tab_olap, text="Консоль логування аналітичного контуру")
        frame_olap_log.pack(fill='both', expand=True, padx=10, pady=5)

        self.text_olap_log = tk.Text(frame_olap_log, bg="#1e1e1e", fg="#d4d4d4", font=("Consolas", 10), state='disabled')
        self.text_olap_log.pack(fill='both', expand=True, padx=5, pady=5)

    # ЛОГУВАННЯ У ВКЛАДЦІ ТРАНЗАКЦІЙ
    def log_message(self, message):
        def update_ui():
            # дозвіл потоку вивести дані у текстове поле
            self.text_log.config(state='normal')
            # вставка повідомлення у кінець тексту
            self.text_log.insert('end', message + "\n")
            # прокручування журналу у кінець
            self.text_log.see('end')
            # повернення блокування на текстове поле
            self.text_log.config(state='disabled')

        # передача оновлення у головний потік інтерфейсу
        self.root.after(0, update_ui)

    # ЛОГУВАННЯ У КОНСОЛІ АНАЛІТИЧНОГО КОНТУРУ OLAP
    def log_olap_message(self, message):
        def update_ui():
            # розблокування консолі для запису нового рядка
            self.text_olap_log.config(state='normal')
            # додавання тексту повідомлення у кінець консолі
            self.text_olap_log.insert('end', message + "\n")
            # автоматичне прокручування до останнього рядка
            self.text_olap_log.see('end')
            # блокування консолі від ручного редагування
            self.text_olap_log.config(state='disabled')

        # безпечний виклик у черзі подій Tkinter
        self.root.after(0, update_ui)

    # ОНОВЛЕННЯ ПОЛІВ МЕТРИК НА ВКЛАДЦІ OLAP
    def update_olap_metrics(self, generated_rows=None, pg_time_ms=None, ch_time_ms=None, pg_bytes=None, ch_bytes=None, speedup=None):
        def apply_metrics():
            # оновлення поля кількості згенерованих рядків
            if generated_rows is not None:
                self.var_gen_rows.set(f"{generated_rows}")
            # оновлення поля часу виконання в PostgreSQL
            if pg_time_ms is not None:
                self.var_pg_time.set(f"{pg_time_ms:.2f}")
            # оновлення поля часу виконання в ClickHouse
            if ch_time_ms is not None:
                self.var_ch_time.set(f"{ch_time_ms:.2f}")
            # оновлення обсягу прочитаних байтів у PostgreSQL
            if pg_bytes is not None:
                self.var_pg_bytes.set(f"{pg_bytes}")
            # оновлення обсягу прочитаних байтів у ClickHouse
            if ch_bytes is not None:
                self.var_ch_bytes.set(f"{ch_bytes}")
            # оновлення коефіцієнта прискорення
            if speedup is not None:
                self.var_speedup.set(f"{speedup:.2f}x")

        # постановка оновлення віджетів у головний потік
        self.root.after(0, apply_metrics)

    # ОБРОБНИК КНОПКИ ГЕНЕРАЦІЇ ДАНИХ У ВКЛАДЦІ OLAP
    def handle_olap_generate(self):
        try:
            # зчитування кількості рядків та розміру пакета з полів введення
            total_rows = int(self.ent_olap_rows.get().strip())
            batch_size = int(self.ent_olap_batch.get().strip())
        except ValueError:
            self.log_olap_message("Помилка: введіть цілі числові значення для кількості рядків та розміру пакета.")
            return

        # запуск генерації в окремому фоновому потоці
        threading.Thread(
            target=DatabaseManager.generate_data,
            args=(total_rows, batch_size),
            kwargs={
                "log_callback": self.log_olap_message,
                "metric_callback": self.update_olap_metrics
            },
            daemon=True
        ).start()

    # ОБРОБНИК КНОПКИ ЗАПУСКУ ETL У ВКЛАДЦІ OLAP
    def handle_olap_etl(self):
        try:
            # зчитування розміру пакета з поля введення
            batch_size = int(self.ent_olap_batch.get().strip())
        except ValueError:
            self.log_olap_message("Помилка: введіть коректне числове значення розміру пакета.")
            return

        # запуск ETL-процесу у фоновому потоці
        threading.Thread(
            target=DatabaseManager.run_etl_pipeline,
            args=(batch_size,),
            kwargs={"log_callback": self.log_olap_message},
            daemon=True
        ).start()

    # ОБРОБНИК КНОПКИ ПОРІВНЯННЯ ПРОДУКТИВНОСТІ ЗАПИТІВ
    def handle_olap_benchmark(self):
        # запуск порівняльного тесту у фоновому потоці
        threading.Thread(
            target=DatabaseManager.run_analytical_benchmark,
            kwargs={
                "log_callback": self.log_olap_message,
                "metric_callback": self.update_olap_metrics
            },
            daemon=True
        ).start()

    # МЕТОД ЗАПУСКУ ПАРАЛЕЛЬНИХ ПОТОКІВ
    def run_parallel_transactions(self):
        # ЗЧИТУВАННЯ ТА ПЕРЕТВОРЕННЯ ДАНИХ З UI
        # отримання ID заліковки з поля введення
        gb_id = int(self.ent_gradebook.get())

        # отримання текстового значення 1 курсу
        course_name1 = self.cb_course1.get()
        # зіставлення з ID курсу
        course_id1 = self.course_map[course_name1]

        # отримання текстового значення 1 оцінки
        g1_val = self.cb_grade1.get()
        # зіставлення з ID оцінки
        g1_id = self.grade_map[g1_val]

        # отримання текстового значення 2 курсу
        course_name2 = self.cb_course2.get()
        # зіставлення з ID курсу
        course_id2 = self.course_map[course_name2]
        # отримання текстового значення 2 оцінки
        g2_val = self.cb_grade2.get()
        # зіставлення з ID оцінки
        g2_id = self.grade_map[g2_val]

        # перевірка прапорця захисту від конкурентного доступу
        use_lock = self.use_lock_var.get()

        self.log_message(f"\nЗАПУСК. БЛОКУВАННЯ: {use_lock}")

        # ІНІЦІАЛІЗАЦІЯ ПОТОКІВ
        t1 = threading.Thread(
            target=DatabaseManager.execute_grade_transaction,
            args=(gb_id, course_id1, g1_id),
            kwargs={
                "thread_name": "Потік 1",
                "use_lock": use_lock,
                "log_callback": self.log_message
            }
        )

        t2 = threading.Thread(
            target=DatabaseManager.execute_grade_transaction,
            args=(gb_id, course_id2, g2_id),
            kwargs={
                "thread_name": "Потік 2",
                "use_lock": use_lock,
                "log_callback": self.log_message
            }
        )
        # запуск потоків
        t1.start()
        t2.start()

    # ЗАВАНТАЖЕННЯ ДАНИХ В ТАБЛИЦЮ ІСТОРІЇ
    def load_history_data(self):
        # ОЧИЩЕННЯ ТАБЛИЦІ ПЕРЕД ОНОВЛЕННЯМ
        for row in self.tree.get_children():
            self.tree.delete(row)

        history = DatabaseManager.get_all_grades_history()
        for record in history:
            formatted_date = record[4].strftime("%Y-%m-%d %H:%M:%S") if record[4] else ""
            self.tree.insert("", "end", values=(record[0], record[1], record[2], record[3], formatted_date))

    # ЗАВАНТАЖЕННЯ ДАНИХ MONGODB
    def load_mongo_data(self):
        self.text_mongo.config(state='normal')
        self.text_mongo.delete(1.0, tk.END)

        try:
            docs = DatabaseManager.get_mongo_course_profiles()

            if not docs:
                self.text_mongo.insert(tk.END, "Колекція порожня.")
            else:
                for count, doc in enumerate(docs, start=1):
                    formatted_doc = json.dumps(doc, indent=4, default=str, ensure_ascii=False)
                    self.text_mongo.insert(tk.END, f"ДОКУМЕНТ #{count}\n")
                    self.text_mongo.insert(tk.END, formatted_doc + "\n\n")

        except Exception as e:
            self.text_mongo.insert(tk.END, f"Помилка отримання даних з MongoDB:\n{e}")
        finally:
            self.text_mongo.config(state='disabled')


# ТОЧКА ВХОДУ
if __name__ == "__main__":
    root = tk.Tk()
    app = GradebookApp(root)
    root.mainloop()