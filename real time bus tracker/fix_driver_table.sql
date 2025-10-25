-- Fix for driver table missing employee_id column
-- Run this SQL command in your MySQL database

-- Option 1: Add the missing employee_id column to driver table
ALTER TABLE driver ADD COLUMN employee_id VARCHAR(50) NULL;

-- Option 2: If you want to remove employee_id from driver table (recommended)
-- ALTER TABLE driver DROP COLUMN employee_id;

-- Check the current structure of your driver table
DESCRIBE driver;
