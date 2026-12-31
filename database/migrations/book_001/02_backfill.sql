-- Repeat with 00_preflight in a fresh session. No concurrent writers.
INSERT INTO book_001_guard
SELECT 'schema', (SELECT COUNT(*) FROM information_schema.tables
    WHERE table_schema = DATABASE() AND engine = 'InnoDB') = 10
    AND (SELECT COUNT(*) FROM information_schema.referential_constraints
         WHERE constraint_schema = DATABASE()) = 12;

CREATE TEMPORARY TABLE book_001_expected (
    user_id BIGINT UNSIGNED NOT NULL,
    book_id BIGINT UNSIGNED NOT NULL,
    subtitle VARCHAR(300),
    isbn VARCHAR(20),
    language VARCHAR(20),
    published_year SMALLINT UNSIGNED,
    PRIMARY KEY (user_id, book_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

START TRANSACTION;
INSERT INTO book_001_expected
SELECT user_id, id,
       IF(REGEXP_LIKE(subtitle, '[^[:space:]]'), subtitle, NULL),
       IF(REGEXP_LIKE(isbn, '[^[:space:]]'), isbn, NULL),
       IF(REGEXP_LIKE(language, '[^[:space:]]'), language, NULL),
       published_year
FROM books
WHERE published_year IS NOT NULL OR REGEXP_LIKE(subtitle, '[^[:space:]]')
   OR REGEXP_LIKE(isbn, '[^[:space:]]') OR REGEXP_LIKE(language, '[^[:space:]]');

INSERT INTO book_editions (user_id, book_id, legacy_book_id, subtitle, isbn, language, published_year)
SELECT s.user_id, s.book_id, s.book_id, s.subtitle, s.isbn, s.language, s.published_year
FROM book_001_expected s
WHERE NOT EXISTS (SELECT 1 FROM book_editions e
                  WHERE e.user_id = s.user_id AND e.legacy_book_id = s.book_id)
ORDER BY s.user_id, s.book_id;
SET @added = ROW_COUNT();

-- Read the temporary table only once per statement.
SELECT COUNT(*) INTO @expected_count FROM book_001_expected;
-- A mismatch aborts the batch before COMMIT. Compare exact bytes, including NULLs.
INSERT INTO book_001_guard
SELECT 'mapping', @expected_count =
                  (SELECT COUNT(*) FROM book_editions WHERE legacy_book_id IS NOT NULL)
    AND NOT EXISTS (
        SELECT 1 FROM book_001_expected s LEFT JOIN book_editions e
          ON e.user_id = s.user_id AND e.legacy_book_id = s.book_id
        WHERE e.id IS NULL OR e.book_id <> s.book_id
           OR NOT (CAST(e.subtitle AS BINARY) <=> CAST(s.subtitle AS BINARY))
           OR NOT (CAST(e.isbn AS BINARY) <=> CAST(s.isbn AS BINARY))
           OR NOT (CAST(e.language AS BINARY) <=> CAST(s.language AS BINARY))
           OR NOT (e.published_year <=> s.published_year)
    );
COMMIT;
SELECT @added AS editions_added;
