import os
import psycopg2
import clickhouse_connect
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
    CH_DB = os.environ["CLICKHOUSE_DB"]
    CH_USER = os.environ["CLICKHOUSE_USER"]
    CH_PASSWORD = os.environ["CLICKHOUSE_PASSWORD"]
    CH_HTTP_PORT = int(os.environ["CLICKHOUSE_HTTP_PORT"])
# негайна зупинка програми за відсутності хоча б однієї змінної
except KeyError as e:
    raise RuntimeError(f"Критична помилка конфігурації: відсутня змінна оточення {e}")

# формування рядка підключення до PostgreSQL
DSN = f"dbname={PG_DB} user={PG_USER} password={PG_PASSWORD} host=localhost port={PG_PORT}"


# ГОЛОВНА ФУНКЦІЯ ПЕРЕНЕСЕННЯ ДАНИХ З POSTGRESQL ДО CLICKHOUSE
def run_etl(batch_size: int = 50_000):
    pg = None
    pg_cur = None
    ch = None
    try:
        # підключення до джерела даних PostgreSQL
        pg = psycopg2.connect(DSN)
        # підключення до цільового сховища ClickHouse через HTTP-інтерфейс
        ch = clickhouse_connect.get_client(
            host="localhost",
            port=CH_HTTP_PORT,
            username=CH_USER,
            password=CH_PASSWORD,
            database=CH_DB
        )

        # ОЧИЩЕННЯ ЦІЛЬОВИХ ТАБЛИЦЬ ПЕРЕД ПОВНИМ ЗАВАНТАЖЕННЯМ
        # видалення попередніх даних у таблицях вимірів та фактів
        for table in ["dim_student", "dim_semester", "dim_course", "fact_grades"]:
            ch.command(f"TRUNCATE TABLE {table}")

        # ПЕРЕНЕСЕННЯ ДОВІДНИКОВИХ ТАБЛИЦЬ У ВИМІРИ СХЕМИ ЗІРКА
        with pg.cursor() as cur:
            # вибірка та вставка даних виміру студентів
            cur.execute("SELECT student_id, full_name FROM students;")
            ch.insert("dim_student", cur.fetchall(), column_names=["student_id", "full_name"])

            # вибірка та вставка даних виміру семестрів
            cur.execute("SELECT semester_id, semester_name FROM semesters;")
            ch.insert("dim_semester", cur.fetchall(), column_names=["semester_id", "semester_name"])

            # денормалізація курсів і викладачів та вставка у вимір курсів
            cur.execute("""
                SELECT c.course_id, c.course_name, t.full_name
                FROM courses c
                JOIN teachers t ON c.teacher_id = t.teacher_id;
            """)
            ch.insert("dim_course", cur.fetchall(), column_names=["course_id", "course_name", "teacher_name"])

        # ПОТОКОВЕ ЧИТАННЯ ТА ПАКЕТНЕ ЗАВАНТАЖЕННЯ ТАБЛИЦІ ФАКТІВ
        # ініціалізація серверного курсора за іменем для порційного вивантаження даних
        pg_cur = pg.cursor(name="etl_cursor")
        # виконання запиту вибірки фактів із приведенням типу timestamp до date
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

        # порційне вивантаження готових пакетів із серверного курсора через fetchmany
        while True:
            rows = pg_cur.fetchmany(batch_size)
            if not rows:
                break
            ch.insert(
                "fact_grades",
                rows,
                column_names=["grade_record_id", "student_id", "course_id", "semester_id", "grade_value", "event_date"]
            )

        print("ETL завершено успішно.")

    except Exception as e:
        print(f"Помилка під час виконання ETL-перенесення: {e}")
        raise
    finally:
        # закриття серверного курсора та з'єднань із СУБД
        if pg_cur:
            pg_cur.close()
        if pg:
            pg.close()
        if ch:
            ch.close()


# ТОЧКА ВХОДУ СКРИПТА
if __name__ == "__main__":
    run_etl()