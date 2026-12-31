-- Once per fresh eight-table fixture, after 00_preflight in the same session.
INSERT INTO book_001_guard
SELECT 'ddl', (SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE()) = 8
    AND (SELECT COUNT(*) FROM information_schema.referential_constraints
         WHERE constraint_schema = DATABASE()) = 10;

ALTER TABLE books
    ADD COLUMN original_title VARCHAR(300) NULL,
    ADD UNIQUE KEY uq_books_owner_id (user_id, id),
    ADD CONSTRAINT ck_books_title CHECK (REGEXP_LIKE(title, '[^[:space:]]'));

CREATE TABLE book_editions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    book_id BIGINT UNSIGNED NOT NULL,
    legacy_book_id BIGINT UNSIGNED NULL,
    title VARCHAR(300),
    subtitle VARCHAR(300),
    publisher VARCHAR(255),
    language VARCHAR(20),
    format VARCHAR(40),
    page_count INT UNSIGNED,
    summary TEXT,
    cover_key VARCHAR(255),
    isbn VARCHAR(20),
    isbn_normalized VARCHAR(13),
    published_year SMALLINT UNSIGNED,
    published_month TINYINT UNSIGNED,
    published_day TINYINT UNSIGNED,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_editions_owner_id (user_id, id),
    UNIQUE KEY uq_editions_legacy (user_id, legacy_book_id),
    KEY ix_editions_book (user_id, book_id),
    KEY ix_editions_isbn (user_id, isbn_normalized),
    CONSTRAINT fk_editions_book FOREIGN KEY (user_id, book_id)
        REFERENCES books (user_id, id) ON DELETE RESTRICT,
    CONSTRAINT ck_editions_legacy CHECK (legacy_book_id IS NULL OR legacy_book_id = book_id),
    CONSTRAINT ck_editions_pages CHECK (page_count IS NULL OR page_count > 0),
    CONSTRAINT ck_editions_year CHECK (published_year IS NULL OR published_year BETWEEN 1 AND 9999),
    CONSTRAINT ck_editions_month CHECK (published_month IS NULL OR
        (published_year IS NOT NULL AND published_month BETWEEN 1 AND 12)),
    CONSTRAINT ck_editions_day CHECK (published_day IS NULL OR
        (published_month IS NOT NULL AND published_day BETWEEN 1 AND 31))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE book_copies (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    edition_id BIGINT UNSIGNED NOT NULL,
    holding_status VARCHAR(20) NOT NULL,
    purchased_on DATE,
    storage_location VARCHAR(255),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY ix_copies_edition (user_id, edition_id),
    CONSTRAINT fk_copies_edition FOREIGN KEY (user_id, edition_id)
        REFERENCES book_editions (user_id, id) ON DELETE RESTRICT,
    CONSTRAINT ck_copies_status CHECK (
        CAST(holding_status AS BINARY) IN ('owned','borrowed','sold','returned'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
