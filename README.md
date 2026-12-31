# Gradebook System — Multi-Database OLTP & OLAP Platform

A containerized multi-database desktop application that combines relational (**PostgreSQL**), document-oriented (**MongoDB**), and columnar analytical (**ClickHouse**) storage.

## Key Features

- **Polyglot Persistence & Containerization:** Deployed PostgreSQL (transactional data), MongoDB (semi-structured course profiles), and ClickHouse (analytical storage) in a Docker Compose environment, integrated via a Python desktop UI.
- **Concurrency & ACID Transactions:** Built a multithreaded PostgreSQL transaction simulator to reproduce the lost-update anomaly and resolve it using row-level locking (`SELECT ... FOR UPDATE`).
- **Star Schema & Batch ETL:** Designed a ClickHouse Star Schema with a composite sorting key (`(event_date, student_id)`). Implemented a synthetic data generator (500k+ rows) and a batch ETL pipeline using PostgreSQL server-side named cursors.
- **Performance Benchmarking:** Automated analytical query comparisons between PostgreSQL and ClickHouse by parsing `EXPLAIN (ANALYZE, BUFFERS)` execution plans and `system.query_log` metrics.

## Tech Stack

- **Databases:** PostgreSQL, MongoDB, ClickHouse
- **Backend & UI:** Python (`psycopg2`, `pymongo`, `clickhouse-connect`, `Tkinter`)
- **Infrastructure:** Docker Compose

## Application Preview

<p align="center">
  <img width="1313" height="938" alt="image" src="https://github.com/user-attachments/assets/6606d2b4-1d7c-4cac-ae0c-1e861a7df83b" />
</p>

<p align="center">
  <img src="https://github.com/user-attachments/assets/0796ff3c-9391-4805-b268-ddbadfbea515" alt="Gradebook System Desktop Application" width="90%" />
</p>
