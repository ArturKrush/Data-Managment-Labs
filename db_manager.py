import os
import re
import random
import datetime
import psycopg2
from pymongo import MongoClient
from dotenv import load_dotenv
# Додано клієнтську бібліотеку для ClickHouse
import clickhouse_connect

# ЗАВАНТАЖЕННЯ ТА ПЕРЕВІРКА ЗМІННИХ ОТОЧЕННЯ
# завантаження змінних з файлу .env до os.environ
load_dotenv()

# отримання параметрів підключення зі змінних оточення без значень за замовчуванням
try:
    PG_DB = os.environ["POSTGRES_DB"]
    PG_USER = os.environ["POSTGRES_USER"]
    PG_PASSWORD = os.environ["POSTGRES_PASSWORD"]
    PG_PORT = os.environ["POSTGRES_PORT"]
    MONGO_USERNAME = os.environ["MONGO_INITDB_ROOT_USERNAME"]
    MONGO_PASSWORD = os.environ["MONGO_INITDB_ROOT_PASSWORD"]
    MONGO_PORT = os.environ["MONGO_PORT"]
    CH_DB = os.environ["CLICKHOUSE_DB"]
    CH_USER = os.environ["CLICKHOUSE_USER"]
    CH_PASSWORD = os.environ["CLICKHOUSE_PASSWORD"]
    CH_HTTP_PORT = int(os.environ["CLICKHOUSE_HTTP_PORT"])
# негайна зупинка програми, якщо хоча б однієї змінної немає
except KeyError as e:
    raise RuntimeError(f"Критична помилка конфігурації: відсутня змінна оточення {e}")

# ФОРМУВАННЯ РЯДКІВ ПІДКЛЮЧЕННЯ
PG_DSN = f"dbname={PG_DB} user={PG_USER} password={PG_PASSWORD} host=localhost port={PG_PORT}"
MONGO_URI = f"mongodb://{MONGO_USERNAME}:{MONGO_PASSWORD}@localhost:{MONGO_PORT}/?authSource=admin"


# КЛАС УПРАВЛІННЯ БАЗАМИ ДАНИХ
class DatabaseManager:

    # ОТРИМАННЯ СПИСКУ КУРСІВ З POSTGRESQL
    @staticmethod
    def get_courses():
        conn = None
        cur = None
        try:
            conn = psycopg2.connect(PG_DSN)
            cur = conn.cursor()
            cur.execute("SELECT course_id, course_name FROM courses ORDER BY course_id;")
            return cur.fetchall()
        except Exception as e:
            print(f"Помилка читання списку курсів з PostgreSQL: {e}")
            raise
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    # ОТРИМАННЯ ДОВІДНИКА БАЛІВ З POSTGRESQL
    @staticmethod
    def get_grades():
        conn = None
        cur = None
        try:
            conn = psycopg2.connect(PG_DSN)
            cur = conn.cursor()
            cur.execute("SELECT grade_id, grade_value FROM grade_types ORDER BY grade_value;")
            return cur.fetchall()
        except Exception as e:
            print(f"Помилка читання довідника оцінок з PostgreSQL: {e}")
            raise
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    # ВИКОНАННЯ ТРАНЗАКЦІЇ ВИСТАВЛЕННЯ ОЦІНКИ У POSTGRESQL
    @staticmethod
    def execute_grade_transaction(gradebook_id: int, course_id: int, grade_id: int, thread_name: str = "Потік", use_lock: bool = False, log_callback=None):
        conn = None
        cur = None
        try:
            conn = psycopg2.connect(PG_DSN)
            cur = conn.cursor()

            # вибір запиту з песимістичним блокуванням або без нього
            if use_lock:
                cur.execute(
                    "SELECT grade_count, total_score FROM gradebooks WHERE gradebook_id = %s FOR UPDATE;",
                    (gradebook_id,)
                )
            else:
                cur.execute(
                    "SELECT grade_count, total_score FROM gradebooks WHERE gradebook_id = %s;",
                    (gradebook_id,)
                )

            row = cur.fetchone()
            if not row:
                raise ValueError(f"Залікову книжку з ID {gradebook_id} не знайдено.")
            curr_count, curr_total = row

            # отримання числового значення оцінки
            cur.execute("SELECT grade_value FROM grade_types WHERE grade_id = %s;", (grade_id,))
            grade_val = cur.fetchone()[0]

            if log_callback:
                log_callback(f"[{thread_name}] Прочитано стан: оцінок = {curr_count}, сума = {curr_total}. Додається бал: {grade_val}")

            # перевірка наявності колонки semester_id у таблиці grades
            cur.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'grades' AND column_name = 'semester_id'
                );
            """)
            has_semester_col = cur.fetchone()[0]

            # запис нової оцінки в історію
            if has_semester_col:
                cur.execute(
                    "INSERT INTO grades (gradebook_id, course_id, grade_id, semester_id) VALUES (%s, %s, %s, 1);",
                    (gradebook_id, course_id, grade_id)
                )
            else:
                cur.execute(
                    "INSERT INTO grades (gradebook_id, course_id, grade_id) VALUES (%s, %s, %s);",
                    (gradebook_id, course_id, grade_id)
                )

            # обчислення та запис оновлених агрегатів
            new_count = curr_count + 1
            new_total = curr_total + grade_val
            cur.execute(
                "UPDATE gradebooks SET grade_count = %s, total_score = %s WHERE gradebook_id = %s;",
                (new_count, new_total, gradebook_id)
            )
            conn.commit()

            if log_callback:
                log_callback(f"[{thread_name}] Зафіксовано: оцінок = {new_count}, сума = {new_total}")

        except Exception as e:
            if conn:
                conn.rollback()
            err_msg = f"[{thread_name}] Помилка виконання транзакції: {e}"
            print(err_msg)
            if log_callback:
                log_callback(err_msg)
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    # ОТРИМАННЯ ІСТОРІЇ ОЦІНОК З POSTGRESQL
    @staticmethod
    def get_all_grades_history():
        conn = None
        cur = None
        try:
            conn = psycopg2.connect(PG_DSN)
            cur = conn.cursor()
            cur.execute("""
                SELECT g.grade_record_id,
                       s.full_name,
                       c.course_name,
                       gt.grade_value,
                       g.created_at
                FROM grades g
                JOIN gradebooks gb ON g.gradebook_id = gb.gradebook_id
                JOIN students s ON gb.student_id = s.student_id
                JOIN courses c ON g.course_id = c.course_id
                JOIN grade_types gt ON g.grade_id = gt.grade_id
                ORDER BY g.grade_record_id DESC
                LIMIT 500;
            """)
            return cur.fetchall()
        except Exception as e:
            print(f"Помилка отримання історії оцінок з PostgreSQL: {e}")
            raise
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    # ОТРИМАННЯ ДОКУМЕНТІВ MONGODB
    @staticmethod
    def get_mongo_course_profiles():
        # створення клієнта MongoDB із обмеженням часу очікування
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)
        try:
            # звернення до бази даних за назвою зі змінної оточення PG_DB
            db = client[PG_DB]
            # вибірка всіх документів колекції course_profiles
            docs = list(db["course_profiles"].find())
            return docs
        except Exception as e:
            # логування помилки та прокидання винятку для відображення в UI
            print(f"Помилка читання документів з MongoDB: {e}")
            raise
        finally:
            # обов'язкове закриття з'єднання з MongoDB
            client.close()

    # ПЕРЕВІРКА СТАТУСУ ПІДКЛЮЧЕНЬ ДО УСІХ СУБД
    @staticmethod
    def get_connections_status():
        # перевірка доступності PostgreSQL
        pg_ok = False
        try:
            conn = psycopg2.connect(PG_DSN, connect_timeout=2)
            conn.close()
            pg_ok = True
        except Exception as e:
            print(f"Попередження: PostgreSQL недоступний ({e})")

        # перевірка доступності MongoDB
        mongo_ok = False
        try:
            client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)
            client.admin.command("ping")
            client.close()
            mongo_ok = True
        except Exception as e:
            print(f"Попередження: MongoDB недоступна ({e})")

        # перевірка доступності ClickHouse
        ch_ok = False
        try:
            ch = clickhouse_connect.get_client(
                host="localhost",
                port=CH_HTTP_PORT,
                username=CH_USER,
                password=CH_PASSWORD,
                connect_timeout=2
            )
            ch.command("SELECT 1")
            ch.close()
            ch_ok = True
        except Exception as e:
            print(f"Попередження: ClickHouse недоступний ({e})")

        # формування підсумкового рядка стану підключень на основі змінних конфігурації
        pg_str = f"PostgreSQL (localhost:{PG_PORT}/{PG_DB}: {'активно' if pg_ok else 'недоступно'})"
        mongo_str = f"MongoDB (localhost:{MONGO_PORT}/{PG_DB}: {'активно' if mongo_ok else 'недоступно'})"
        ch_str = f"ClickHouse (localhost:{CH_HTTP_PORT}/{CH_DB}: {'активно' if ch_ok else 'недоступно'})"
        return f"{pg_str} | {mongo_str} | {ch_str}"

    # СТВОРЕННЯ СХЕМИ ЗІРКА У CLICKHOUSE
    @staticmethod
    def init_clickhouse_schema(log_callback=None):
        ch = None
        try:
            # ініціалізація клієнта ClickHouse
            ch = clickhouse_connect.get_client(
                host="localhost",
                port=CH_HTTP_PORT,
                username=CH_USER,
                password=CH_PASSWORD
            )
            # створення бази даних та таблиць вимірів і фактів
            ch.command(f"CREATE DATABASE IF NOT EXISTS {CH_DB}")
            ch.command(f"""
                CREATE TABLE IF NOT EXISTS {CH_DB}.dim_student (
                    student_id UInt32,
                    full_name String
                ) ENGINE = MergeTree() ORDER BY student_id
            """)
            ch.command(f"""
                CREATE TABLE IF NOT EXISTS {CH_DB}.dim_semester (
                    semester_id UInt8,
                    semester_name String
                ) ENGINE = MergeTree() ORDER BY semester_id
            """)
            ch.command(f"""
                CREATE TABLE IF NOT EXISTS {CH_DB}.dim_course (
                    course_id UInt32,
                    course_name String,
                    teacher_name String
                ) ENGINE = MergeTree() ORDER BY course_id
            """)
            ch.command(f"""
                CREATE TABLE IF NOT EXISTS {CH_DB}.fact_grades (
                    grade_record_id UInt64,
                    student_id UInt32,
                    course_id UInt32,
                    semester_id UInt8,
                    grade_value UInt8,
                    event_date Date
                ) ENGINE = MergeTree() ORDER BY (event_date, student_id)
            """)
            if log_callback:
                log_callback("Схему зірка у ClickHouse перевірено та підготовлено.")
        except Exception as e:
            err_msg = f"Помилка ініціалізації схеми ClickHouse: {e}"
            print(err_msg)
            if log_callback:
                log_callback(err_msg)
            raise
        finally:
            if ch:
                ch.close()

    # ГЕНЕРАЦІЯ СИНТЕТИЧНИХ ДАНИХ У POSTGRESQL
    @staticmethod
    def generate_data(total_rows: int, batch_size: int, log_callback=None, metric_callback=None):
        if log_callback:
            log_callback(f"Запуск генерації даних у PostgreSQL: кількість рядків = {total_rows}, розмір пакета = {batch_size}.")

        conn = None
        cur = None
        try:
            # відкриття з'єднання з PostgreSQL
            conn = psycopg2.connect(PG_DSN)
            cur = conn.cursor()

            # довідникові списки семестрів, викладачів та курсів
            semesters = [
                (1, "2024/2025-Осінь", datetime.date(2024, 9, 1), datetime.date(2025, 1, 31)),
                (2, "2025-Весна", datetime.date(2025, 2, 1), datetime.date(2025, 6, 30)),
                (3, "2025/2026-Осінь", datetime.date(2025, 9, 1), datetime.date(2026, 1, 31)),
                (4, "2026-Весна", datetime.date(2026, 2, 1), datetime.date(2026, 6, 30)),
                (5, "2026/2027-Осінь", datetime.date(2026, 9, 1), datetime.date(2026, 11, 5)),
            ]
            extra_teachers = [
                "Шевченко Т.Г.", "Бондаренко О.В.", "Ткаченко М.С.",
                "Кравченко І.П.", "Мельник В.А."
            ]
            extra_courses = [
                "Розподілені системи", "Комп'ютерний зір", "Глибоке навчання",
                "Кібербезпека", "Хмарні технології", "Аналіз даних",
                "Проєктування мікросервісів", "Алгоритми і структури даних"
            ]

            # створення таблиці семестрів та додавання стовпця semester_id
            cur.execute("""
                CREATE TABLE IF NOT EXISTS semesters (
                    semester_id SERIAL PRIMARY KEY,
                    semester_name VARCHAR(30) NOT NULL UNIQUE
                );
                ALTER TABLE grades ADD COLUMN IF NOT EXISTS semester_id INTEGER REFERENCES semesters(semester_id);
            """)
            for sem_id, sem_name, _, _ in semesters:
                cur.execute(
                    "INSERT INTO semesters (semester_id, semester_name) VALUES (%s, %s) ON CONFLICT (semester_id) DO NOTHING;",
                    (sem_id, sem_name)
                )

            # заповнення можливих порожніх значень semester_id та встановлення обмеження NOT NULL
            cur.execute("UPDATE grades SET semester_id = 1 WHERE semester_id IS NULL;")
            cur.execute("ALTER TABLE grades ALTER COLUMN semester_id SET NOT NULL;")

            # доповнення таблиці викладачів
            cur.execute("SELECT full_name FROM teachers;")
            existing_teachers = {r[0] for r in cur.fetchall()}
            for t_name in extra_teachers:
                if t_name not in existing_teachers:
                    cur.execute("INSERT INTO teachers (full_name) VALUES (%s);", (t_name,))

            # отримання всіх ідентифікаторів викладачів для розподілу курсів
            cur.execute("SELECT teacher_id FROM teachers ORDER BY teacher_id;")
            teacher_ids = [r[0] for r in cur.fetchall()]

            # додавання курсів із прив'язкою до різних викладачів
            for idx, c_title in enumerate(extra_courses):
                t_id = teacher_ids[idx % len(teacher_ids)]
                cur.execute(
                    "INSERT INTO courses (course_name, teacher_id) VALUES (%s, %s) ON CONFLICT (course_name) DO NOTHING;",
                    (c_title, t_id)
                )

            # отримання поточної кількості студентів та доповнення до 1000 записів
            cur.execute("SELECT COUNT(*) FROM students;")
            curr_st_count = cur.fetchone()[0]
            for i in range(curr_st_count + 1, 1001):
                cur.execute("INSERT INTO students (full_name) VALUES (%s);", (f"Студент_{i}",))

            # створення залікових книжок для нових студентів
            cur.execute("SELECT student_id FROM gradebooks;")
            existing_gb = {r[0] for r in cur.fetchall()}
            cur.execute("SELECT student_id FROM students ORDER BY student_id;")
            for (st_id,) in cur.fetchall():
                if st_id not in existing_gb:
                    cur.execute("INSERT INTO gradebooks (student_id, grade_count, total_score) VALUES (%s, 0, 0);", (st_id,))

            conn.commit()

            # отримання списків ключів для генерації оцінок
            cur.execute("SELECT gradebook_id FROM gradebooks;")
            gb_ids = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT course_id FROM courses;")
            c_ids = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT grade_id FROM grade_types;")
            g_ids = [r[0] for r in cur.fetchall()]

            # внутрішня функція формування та запису одного пакета заданого розміру
            def insert_packet(packet_len: int):
                packet = []
                for _ in range(packet_len):
                    sem_id, _, start_d, end_d = random.choice(semesters)
                    delta_days = (end_d - start_d).days
                    chosen_date = start_d + datetime.timedelta(days=random.randint(0, delta_days))
                    r_time = datetime.time(random.randint(8, 18), random.randint(0, 59), random.randint(0, 59))
                    ts = datetime.datetime.combine(chosen_date, r_time)
                    packet.append((random.choice(gb_ids), random.choice(c_ids), random.choice(g_ids), sem_id, ts))

                cur.executemany(
                    "INSERT INTO grades (gradebook_id, course_id, grade_id, semester_id, created_at) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    packet
                )
                conn.commit()

            # обчислення кількості повних пакетів та залишку через цілочисельне ділення
            full_batches = total_rows // batch_size
            remainder = total_rows % batch_size

            # запис усіх повних пакетів
            for _ in range(full_batches):
                insert_packet(batch_size)

            # запис залишкових рядків за їх наявності
            if remainder > 0:
                insert_packet(remainder)

            # консистентне оновлення сумарних балів та кількості оцінок у залікових книжках
            cur.execute("""
                UPDATE gradebooks gb
                SET grade_count = COALESCE(sub.cnt, 0),
                    total_score = COALESCE(sub.total, 0)
                FROM (
                    SELECT g.gradebook_id,
                           COUNT(*) AS cnt,
                           SUM(gt.grade_value) AS total
                    FROM grades g
                    JOIN grade_types gt ON g.grade_id = gt.grade_id
                    GROUP BY g.gradebook_id
                ) sub
                WHERE gb.gradebook_id = sub.gradebook_id;
            """)
            conn.commit()

            # отримання загальної кількості записів у таблиці grades
            cur.execute("SELECT COUNT(*) FROM grades;")
            total_in_db = cur.fetchone()[0]

            if log_callback:
                log_callback(f"Генерацію завершено успішно. Додано рядків: {total_rows}. Усього в таблиці grades: {total_in_db}.")
            if metric_callback:
                metric_callback(generated_rows=total_in_db)

        except Exception as e:
            if conn:
                conn.rollback()
            err_msg = f"Помилка під час генерації даних у PostgreSQL: {e}"
            print(err_msg)
            if log_callback:
                log_callback(err_msg)
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    # ВИКОНАННЯ ПАКЕТНОГО ETL-ПЕРЕНЕСЕННЯ ДО CLICKHOUSE
    @staticmethod
    def run_etl_pipeline(batch_size: int, log_callback=None):
        pg = None
        pg_cur = None
        ch = None
        try:
            # гарантування наявності таблиць у ClickHouse перед перенесенням
            DatabaseManager.init_clickhouse_schema(log_callback=log_callback)

            if log_callback:
                log_callback(f"Початок ETL-перенесення з PostgreSQL до ClickHouse. Розмір пакета: {batch_size}.")

            pg = psycopg2.connect(PG_DSN)
            ch = clickhouse_connect.get_client(
                host="localhost",
                port=CH_HTTP_PORT,
                username=CH_USER,
                password=CH_PASSWORD,
                database=CH_DB
            )

            # очищення таблиць ClickHouse перед завантаженням
            for tbl in ["dim_student", "dim_semester", "dim_course", "fact_grades"]:
                ch.command(f"TRUNCATE TABLE {tbl}")

            # завантаження таблиць вимірів
            with pg.cursor() as cur:
                cur.execute("SELECT student_id, full_name FROM students;")
                students_data = cur.fetchall()
                ch.insert("dim_student", students_data, column_names=["student_id", "full_name"])

                cur.execute("SELECT semester_id, semester_name FROM semesters;")
                semesters_data = cur.fetchall()
                ch.insert("dim_semester", semesters_data, column_names=["semester_id", "semester_name"])

                cur.execute("""
                    SELECT c.course_id, c.course_name, t.full_name
                    FROM courses c
                    JOIN teachers t ON c.teacher_id = t.teacher_id;
                """)
                courses_data = cur.fetchall()
                ch.insert("dim_course", courses_data, column_names=["course_id", "course_name", "teacher_name"])

            # потокове читання та пакетна вставка таблиці фактів через серверний курсор
            pg_cur = pg.cursor(name="etl_cursor")
            pg_cur.execute("""
                SELECT g.grade_record_id,
                       gb.student_id,
                       g.course_id,
                       g.semester_id,
                       gt.grade_value,
                       g.created_at::date AS event_date
                FROM grades g
                JOIN gradebooks gb ON g.gradebook_id = gb.gradebook_id
                JOIN grade_types gt ON g.grade_id = gt.grade_id;
            """)

            total_transferred = 0
            while True:
                rows = pg_cur.fetchmany(batch_size)
                if not rows:
                    break
                ch.insert(
                    "fact_grades",
                    rows,
                    column_names=["grade_record_id", "student_id", "course_id", "semester_id", "grade_value", "event_date"]
                )
                total_transferred += len(rows)

            if log_callback:
                log_callback(
                    f"ETL завершено успішно. Перенесено у fact_grades: {total_transferred} рядків "
                    f"(dim_student: {len(students_data)}, dim_course: {len(courses_data)}, dim_semester: {len(semesters_data)})."
                )

        except Exception as e:
            err_msg = f"Помилка під час виконання ETL: {e}"
            print(err_msg)
            if log_callback:
                log_callback(err_msg)
        finally:
            if pg_cur:
                pg_cur.close()
            if pg:
                pg.close()
            if ch:
                ch.close()

    # ПОРІВНЯННЯ ПРОДУКТИВНОСТІ АНАЛІТИЧНОГО ЗАПИТУ В POSTGRESQL ТА CLICKHOUSE
    @staticmethod
    def run_analytical_benchmark(log_callback=None, metric_callback=None):
        if log_callback:
            log_callback("Запуск порівняльного аналітичного запиту за 2025 рік у PostgreSQL та ClickHouse.")

        pg = None
        pg_cur = None
        ch = None
        try:
            # ВИКОНАННЯ ЗАПИТУ ТА EXPLAIN (ANALYZE, BUFFERS) У POSTGRESQL (2 ЗАПИТИ)
            pg = psycopg2.connect(PG_DSN)
            pg_cur = pg.cursor()

            pg_query = """
                SELECT s.full_name,
                       COUNT(*) AS grades_count,
                       ROUND(AVG(gt.grade_value), 2) AS avg_grade
                FROM grades g
                JOIN gradebooks gb ON g.gradebook_id = gb.gradebook_id
                JOIN students s ON gb.student_id = s.student_id
                JOIN grade_types gt ON g.grade_id = gt.grade_id
                WHERE g.created_at BETWEEN '2025-01-01 00:00:00' AND '2025-12-31 23:59:59'
                GROUP BY s.student_id, s.full_name
                ORDER BY avg_grade DESC
            """

            # перше виконання: отримання текстового плану EXPLAIN (ANALYZE, BUFFERS) та розбір метрик
            pg_cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + pg_query)
            explain_lines = [row[0] for row in pg_cur.fetchall()]
            explain_text = "\n".join(explain_lines)

            # друге виконання: отримання самих рядків аналітичного результату
            pg_cur.execute(pg_query + " LIMIT 5;")
            pg_sample_rows = pg_cur.fetchall()

            # витягнення часу виконання (Execution Time) із тексту плану
            pg_time_ms = 0.0
            for line in explain_lines:
                time_match = re.search(r"Execution Time:\s*([\d.]+)\s*ms", line)
                if time_match:
                    pg_time_ms = float(time_match.group(1))

            # витягнення кількості буферів з кореневого рядка плану (перший рядок Buffers:)
            shared_hit = 0
            shared_read = 0
            for line in explain_lines:
                if "Buffers: shared" in line:
                    hit_match = re.search(r"hit=(\d+)", line)
                    read_match = re.search(r"read=(\d+)", line)
                    if hit_match:
                        shared_hit = int(hit_match.group(1))
                    if read_match:
                        shared_read = int(read_match.group(1))
                    break

            # обчислення обсягу прочитаних даних у байтах (1 блок = 8192 байти)
            pg_bytes = (shared_hit + shared_read) * 8192

            # ВИКОНАННЯ ЗАПИТУ ТА ЗНЯТТЯ МЕТРИК У CLICKHOUSE
            ch = clickhouse_connect.get_client(
                host="localhost",
                port=CH_HTTP_PORT,
                username=CH_USER,
                password=CH_PASSWORD,
                database=CH_DB
            )

            ch_query = f"""
                SELECT ds.full_name,
                       COUNT(*) AS grades_count,
                       ROUND(AVG(fg.grade_value), 2) AS avg_grade
                FROM {CH_DB}.fact_grades fg
                JOIN {CH_DB}.dim_student ds ON fg.student_id = ds.student_id
                WHERE fg.event_date BETWEEN '2025-01-01' AND '2025-12-31'
                GROUP BY fg.student_id, ds.full_name
                ORDER BY avg_grade DESC
            """
            ch_res = ch.query(ch_query)
            ch_sample_rows = ch_res.result_rows[:5]

            # скидання буфера логів у таблицю system.query_log
            ch.command("SYSTEM FLUSH LOGS")

            # вибірка метрик виконання з системної таблиці system.query_log
            q_log = ch.query(f"""
                SELECT query_duration_ms, read_rows, read_bytes
                FROM system.query_log
                WHERE type = 'QueryFinish'
                  AND query LIKE '%JOIN {CH_DB}.dim_student%'
                ORDER BY event_time DESC
                LIMIT 1
            """).result_rows

            if q_log:
                ch_time_ms = float(q_log[0][0])
                ch_read_rows = int(q_log[0][1])
                ch_bytes = int(q_log[0][2])
            else:
                ch_time_ms = 0.0
                ch_read_rows = 0
                ch_bytes = 0

            # обчислення коефіцієнта прискорення
            speedup = (pg_time_ms / ch_time_ms) if ch_time_ms > 0 else 0.0

            # виведення результатів запитів та системних метрик у консоль логування
            if log_callback:
                log_callback("Результат запиту PostgreSQL (перші 5 записів рейтингу):")
                for r in pg_sample_rows:
                    log_callback(f"  Студент: {r[0]}, Кількість оцінок: {r[1]}, Середній бал: {r[2]}")
                log_callback("План виконання EXPLAIN (ANALYZE, BUFFERS) у PostgreSQL:")
                log_callback(explain_text)
                log_callback(f"Підсумок PostgreSQL: час = {pg_time_ms:.2f} мс, буфери (hit={shared_hit}, read={shared_read}), обсяг = {pg_bytes} байт.")

                log_callback("Результат запиту ClickHouse (перші 5 записів рейтингу):")
                for r in ch_sample_rows:
                    log_callback(f"  Студент: {r[0]}, Кількість оцінок: {r[1]}, Середній бал: {r[2]}")
                log_callback(
                    f"Результат вибірки з system.query_log у ClickHouse: "
                    f"query_duration_ms = {ch_time_ms:.2f} мс, read_rows = {ch_read_rows}, read_bytes = {ch_bytes} байт."
                )
                log_callback(f"Коефіцієнт прискорення (PostgreSQL / ClickHouse): {speedup:.2f} разів.")

            if metric_callback:
                metric_callback(
                    pg_time_ms=pg_time_ms,
                    ch_time_ms=ch_time_ms,
                    pg_bytes=pg_bytes,
                    ch_bytes=ch_bytes,
                    speedup=speedup
                )

        except Exception as e:
            err_msg = f"Помилка під час порівняння продуктивності запитів: {e}"
            print(err_msg)
            if log_callback:
                log_callback(err_msg)
        finally:
            if pg_cur:
                pg_cur.close()
            if pg:
                pg.close()
            if ch:
                ch.close()