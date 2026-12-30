-- СТВОРЕННЯ БАЗИ ДАНИХ АНАЛІТИЧНОГО КОНТУРУ
-- створення бази даних за відсутності
CREATE DATABASE IF NOT EXISTS labdb;

-- СТВОРЕННЯ ТАБЛИЦІ ВИМІРУ СТУДЕНТІВ
-- оголошення структури довідника студентів
CREATE TABLE IF NOT EXISTS labdb.dim_student
(
    student_id UInt32,
    full_name  String
)
-- вибір базового табличного рушія сімейства MergeTree
ENGINE = MergeTree()
-- фізичне впорядкування записів за ідентифікатором студента
ORDER BY student_id;

-- СТВОРЕННЯ ТАБЛИЦІ ВИМІРУ СЕМЕСТРІВ
-- оголошення структури довідника навчальних семестрів
CREATE TABLE IF NOT EXISTS labdb.dim_semester
(
    semester_id   UInt8,
    semester_name String
)
ENGINE = MergeTree()
-- фізичне впорядкування записів за ідентифікатором семестру
ORDER BY semester_id;

-- СТВОРЕННЯ ДЕНОРМАЛІЗОВАНОЇ ТАБЛИЦІ ВИМІРУ КУРСІВ
-- об'єднання даних про курс та викладача в одному вимірі схеми зірка
CREATE TABLE IF NOT EXISTS labdb.dim_course
(
    course_id    UInt32,
    course_name  String,
    teacher_name String
)
ENGINE = MergeTree()
-- фізичне впорядкування записів за ідентифікатором курсу
ORDER BY course_id;

-- СТВОРЕННЯ ЦЕНТРАЛЬНОЇ ТАБЛИЦІ ФАКТІВ ОЦІНОК
-- оголошення структури подій виставлення оцінок
CREATE TABLE IF NOT EXISTS labdb.fact_grades
(
    grade_record_id UInt64,
    student_id      UInt32,
    course_id       UInt32,
    semester_id     UInt8,
    grade_value     UInt8,
    event_date      Date
)
ENGINE = MergeTree()
-- складений ключ сортування для швидкої фільтрації за датою та групування за курсом
ORDER BY (event_date, student_id);