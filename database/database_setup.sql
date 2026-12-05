-- ============================================================
-- AI Lost and Found Verification System  -  database_setup.sql
-- Run once in MySQL Workbench (as root) or:  mysql -u root -p < database/database_setup.sql
-- Requires MySQL 8.0.16+ (CHECK constraints). Django creates the tables.
-- ============================================================

CREATE DATABASE IF NOT EXISTS lost_found_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

-- Dedicated application user. CHANGE the password and use the same one in .env
CREATE USER IF NOT EXISTS 'lostfound_user'@'localhost'
    IDENTIFIED BY 'LostFound@2026';

GRANT ALL PRIVILEGES ON lost_found_db.* TO 'lostfound_user'@'localhost';
-- Django's test runner creates and drops this database:
GRANT ALL PRIVILEGES ON test_lost_found_db.* TO 'lostfound_user'@'localhost';

FLUSH PRIVILEGES;

SHOW DATABASES LIKE 'lost_found_db';
