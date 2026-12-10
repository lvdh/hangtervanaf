-- =====================================================================
-- students.sql -- sample student records for the Hangtervanaf University app
-- Run from the bastion host:
--   psql -h <RDS-endpoint> -U postgres -d studentdb -f students.sql
-- Safe to run again: it recreates the table. All data is made up. Admission criteria: it depends.
-- =====================================================================
DROP TABLE IF EXISTS students;

CREATE TABLE students (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    program    VARCHAR(100) NOT NULL,
    campus     VARCHAR(50)  NOT NULL,
    email      VARCHAR(100) NOT NULL,
    applied_on DATE         NOT NULL
);

INSERT INTO students (name, program, campus, email, applied_on) VALUES
    ('Amira Janssens', 'Faculty of Trade-offs', 'Campus A', 'amira.janssens@student.hangtervanaf.example', '2026-03-02'),
    ('Lucas Peeters', 'School of Well, Actually', 'Campus B', 'lucas.peeters@student.hangtervanaf.example', '2026-03-05'),
    ('Noor Maes', 'Department of Works On My Machine', 'Campus A', 'noor.maes@student.hangtervanaf.example', '2026-03-11'),
    ('Elias Claes', 'Faculty of Trade-offs', 'Campus B', 'elias.claes@student.hangtervanaf.example', '2026-03-18'),
    ('Lina Wouters', 'School of Well, Actually', 'Campus A', 'lina.wouters@student.hangtervanaf.example', '2026-04-01'),
    ('Adam Goossens', 'Department of Works On My Machine', 'Campus B', 'adam.goossens@student.hangtervanaf.example', '2026-04-09'),
    ('Mila De Smet', 'Faculty of Trade-offs', 'Campus A', 'mila.desmet@student.hangtervanaf.example', '2026-04-15'),
    ('Yusuf Hermans', 'School of Well, Actually', 'Campus B', 'yusuf.hermans@student.hangtervanaf.example', '2026-05-03'),
    ('Julie Mertens', 'Department of Works On My Machine', 'Campus A', 'julie.mertens@student.hangtervanaf.example', '2026-05-20'),
    ('Victor Willems', 'Faculty of Trade-offs', 'Campus B', 'victor.willems@student.hangtervanaf.example', '2026-06-07');

SELECT count(*) AS students_loaded FROM students;
