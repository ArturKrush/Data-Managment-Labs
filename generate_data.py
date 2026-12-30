import os
import random
import datetime
import psycopg2
from dotenv import load_dotenv

# ЗАВАНТАЖЕННЯ ТА ПЕРЕВІРКА ЗМІННИХ ОТОЧЕННЯ
# завантаження змінних із файлу .env до os.environ
load_dotenv()

# отримання параметрів підключення зі змінних оточення без значень за замовчуванням
try:
    PG_DB = os.environ["POSTGRES_DB"]
    PG_USER = os.environ["POSTGRES_USER"]
    PG_PASSWORD = os.environ["POSTGRES_PASSWORD"]
    PG_PORT = os.environ["POSTGRES_PORT"]
# негайна зупинка програми за відсутності хоча б однієї змінної
except KeyError as e:
    raise RuntimeError(f"Критична помилка конфігурації: відсутня змінна оточення {e}")

# формування рядка підключення до PostgreSQL
DSN = f"dbname={PG_DB} user={PG_USER} password={PG_PASSWORD} host=localhost port={PG_PORT}"

# ДОВІДНИКОВІ КОНСТАНТИ ДЛЯ ГЕНЕРАЦІЇ
# перелік навчальних семестрів із відповідними календарними межами
SEMESTERS = [
    (1, "2024/2025-Осінь", datetime.date(2024, 9, 1), datetime.date(2025, 1, 31)),
    (2, "2025-Весна", datetime.date(2025, 2, 1), datetime.date(2025, 6, 30)),
    (3, "2025/2026-Осінь", datetime.date(2025, 9, 1), datetime.date(2026, 1, 31)),
    (4, "2026-Весна", datetime.date(2026, 2, 1), datetime.date(2026, 6, 30)),
    (5, "2026/2027-Осінь", datetime.date(2026, 9, 1), datetime.date(2026, 11, 5)),
]

# додаткові викладачі для реалістичного розподілу курсів
EXTRA_TEACHERS = [
    "Шевченко Т.Г.", "Бондаренко О.В.", "Ткаченко М.С.",
    "Кравченко І.П.", "Мельник В.А."
]

# додаткові навчальні дисципліни для наповнення довідника курсів
EXTRA_COURSES = [
    "Розподілені системи", "Комп'ютерний зір", "Глибоке навчання",
    "Кібербезпека", "Хмарні технології", "Аналіз даних",
    "Проєктування мікросервісів", "Алгоритми і структури даних"
]


# ФУНКЦІЯ ГЕНЕРАЦІЇ ВИПАДКОВОЇ ДАТИ ТА ЧАСУ В МЕЖАХ СЕМЕСТРУ
def random_timestamp_in_semester(start_date: datetime.date, end_date: datetime.date) -> datetime.datetime:
    # обчислення кількості днів у діапазоні семестру
    delta_days = (end_date - start_date).days
    # вибір випадкового дня з діапазону
    chosen_date = start_date + datetime.timedelta(days=random.randint(0, delta_days))
    # генерація випадкового робочого часу виставлення оцінки
    random_time = datetime.time(random.randint(8, 18), random.randint(0, 59), random.randint(0, 59))
    # об'єднання дати та часу в об'єкт datetime
    return datetime.datetime.combine(chosen_date, random_time)


# ДОПОМІЖНА ФУНКЦІЯ ФОРМУВАННЯ ТА ВСТАВКИ ОДНОГО ПАКЕТА ЗАПИСІВ
def insert_grade_batch(cur, conn, packet_size: int, gradebook_ids, course_ids, grade_ids):
    # формування списку кортежів заданого розміру пакета
    batch = []
    for _ in range(packet_size):
        sem_id, _, start_d, end_d = random.choice(SEMESTERS)
        batch.append((
            random.choice(gradebook_ids),
            random.choice(course_ids),
            random.choice(grade_ids),
            sem_id,
            random_timestamp_in_semester(start_d, end_d)
        ))
    # пакетна вставка сформованих записів у таблицю grades
    cur.executemany(
        "INSERT INTO grades (gradebook_id, course_id, grade_id, semester_id, created_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        batch
    )
    # фіксація пакета в базі даних
    conn.commit()


# ГОЛОВНА ФУНКЦІЯ ПІДГОТОВКИ СХЕМИ ТА ГЕНЕРАЦІЇ ДАНИХ
def generate_data(total_rows: int = 500_010, batch_size: int = 10_000):
    conn = None
    cur = None
    try:
        # встановлення з'єднання з базою даних PostgreSQL
        conn = psycopg2.connect(DSN)
        # створення курсора для виконання запитів
        cur = conn.cursor()

        # МОДИФІКАЦІЯ РЕЛЯЦІЙНОЇ СХЕМИ ТА ЗАПОВНЕННЯ ДОВІДНИКІВ
        # створення таблиці семестрів та додавання зовнішнього ключа до таблиці оцінок
        cur.execute("""
            CREATE TABLE IF NOT EXISTS semesters (
                semester_id SERIAL PRIMARY KEY,
                semester_name VARCHAR(30) NOT NULL UNIQUE
            );
            ALTER TABLE grades ADD COLUMN IF NOT EXISTS semester_id INTEGER REFERENCES semesters(semester_id);
        """)

        # додавання фіксованих семестрів у довідник
        for sem_id, sem_name, _, _ in SEMESTERS:
            cur.execute(
                "INSERT INTO semesters (semester_id, semester_name) VALUES (%s, %s) ON CONFLICT (semester_id) DO NOTHING;",
                (sem_id, sem_name)
            )
        '''
        прив'язка можливих старих записів без семестру до першого семестру та встановлення NOT NULL
        '''
        cur.execute("UPDATE grades SET semester_id = 1 WHERE semester_id IS NULL;")
        cur.execute("ALTER TABLE grades ALTER COLUMN semester_id SET NOT NULL;")

        # доповнення таблиці викладачів новими записами за їх відсутності
        cur.execute("SELECT full_name FROM teachers;")
        existing_teachers = {row[0] for row in cur.fetchall()}
        for t_name in EXTRA_TEACHERS:
            if t_name not in existing_teachers:
                cur.execute("INSERT INTO teachers (full_name) VALUES (%s);", (t_name,))

        # отримання актуальних ідентифікаторів усіх викладачів
        cur.execute("SELECT teacher_id FROM teachers ORDER BY teacher_id;")
        teacher_ids = [r[0] for r in cur.fetchall()]

        '''
        додавання нових навчальних курсів із рівномірним закріпленням викладачів
        '''
        for idx, course_title in enumerate(EXTRA_COURSES):
            assigned_teacher_id = teacher_ids[idx % len(teacher_ids)]
            cur.execute(
                "INSERT INTO courses (course_name, teacher_id) VALUES (%s, %s) ON CONFLICT (course_name) DO NOTHING;",
                (course_title, assigned_teacher_id)
            )

        # перевірка поточної кількості рядків у таблиці студентів
        cur.execute("SELECT COUNT(*) FROM students;")
        current_students_count = cur.fetchone()[0]
        # доповнення кількості студентів до 1000 записів
        for i in range(current_students_count + 1, 1001):
            cur.execute("INSERT INTO students (full_name) VALUES (%s);", (f"Студент_{i}",))

        # отримання множини студентів, які вже мають залікову книжку
        cur.execute("SELECT student_id FROM gradebooks;")
        existing_gb_students = {row[0] for row in cur.fetchall()}
        # вибірка всіх ідентифікаторів студентів
        cur.execute("SELECT student_id FROM students ORDER BY student_id;")
        # створення залікових книжок для нових студентів
        for (st_id,) in cur.fetchall():
            if st_id not in existing_gb_students:
                cur.execute("INSERT INTO gradebooks (student_id, grade_count, total_score) VALUES (%s, 0, 0);", (st_id,))

        # фіксація підготовчих змін у базі даних
        conn.commit()

        # ЗЧИТУВАННЯ ІДЕНТИФІКАТОРІВ ДЛЯ ГЕНЕРАЦІЇ ФАКТІВ
        # отримання списку ідентифікаторів залікових книжок
        cur.execute("SELECT gradebook_id FROM gradebooks;")
        gradebook_ids = [r[0] for r in cur.fetchall()]
        # отримання списку ідентифікаторів курсів
        cur.execute("SELECT course_id FROM courses;")
        course_ids = [r[0] for r in cur.fetchall()]
        # отримання списку ідентифікаторів фіксованих балів
        cur.execute("SELECT grade_id FROM grade_types;")
        grade_ids = [r[0] for r in cur.fetchall()]

        # ПАКЕТНА ГЕНЕРАЦІЯ ЗАПИСІВ ЧЕРЕЗ ЦІЛОЧИСЕЛЬНЕ ДІЛЕННЯ
        # обчислення кількості повних пакетів та залишку рядків
        full_batches = total_rows // batch_size
        remainder = total_rows % batch_size

        # послідовна генерація та вставка всіх повних пакетів
        for _ in range(full_batches):
            insert_grade_batch(cur, conn, batch_size, gradebook_ids, course_ids, grade_ids)

        # генерація та вставка залишкового пакета за наявності остачі
        if remainder > 0:
            insert_grade_batch(cur, conn, remainder, gradebook_ids, course_ids, grade_ids)

        # УЗГОДЖЕНЕ ОНОВЛЕННЯ АГРЕГАТІВ У ЗАЛІКОВИХ КНИЖКАХ
        '''
        перерахунок кількості оцінок та сумарного бала для кожної залікової книжки
        '''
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
        # фіксація оновлених агрегатів
        conn.commit()
        print(f"Готово: {total_rows} рядків згенеровано, агрегати gradebooks оновлено.")

    except Exception as e:
        # відкат транзакції у разі виникнення помилки
        if conn:
            conn.rollback()
        print(f"Помилка під час генерації даних у PostgreSQL: {e}")
        raise
    finally:
        # закриття курсора та з'єднання
        if cur:
            cur.close()
        if conn:
            conn.close()


# ТОЧКА ВХОДУ СКРИПТА
if __name__ == "__main__":
    generate_data()