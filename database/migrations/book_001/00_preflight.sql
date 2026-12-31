-- Dedicated offline rehearsal only. Run in a fresh fail-fast mysql batch session.
CREATE TEMPORARY TABLE book_001_guard (
    phase VARCHAR(32) PRIMARY KEY,
    ok TINYINT NOT NULL,
    CONSTRAINT ck_book_001_guard CHECK (ok = 1)
) ENGINE=InnoDB;

INSERT INTO book_001_guard
SELECT 'identity', DATABASE() = 'atlas_book_001_test' AND CURRENT_USER() = 'atlas_restore@%'
    AND VERSION() LIKE '8.4.%' AND @@skip_networking = 1 AND @@log_bin = 0
    AND @@foreign_key_checks = 1 AND @@unique_checks = 1
    AND @@sql_mode REGEXP 'STRICT_(TRANS|ALL)_TABLES'
    AND @@hostname = @verified_container;

INSERT INTO book_001_guard
SELECT 'source', COUNT(*) = 8 FROM information_schema.tables
WHERE table_schema = DATABASE() AND engine = 'InnoDB'
  AND table_name IN ('users','authors','books','themes','notes',
                     'book_authors','book_themes','note_themes');

INSERT INTO book_001_guard
SELECT 'books', NOT EXISTS (
    SELECT 1 FROM books b LEFT JOIN users u ON u.id = b.user_id
    WHERE u.id IS NULL OR NOT REGEXP_LIKE(b.title, '[^[:space:]]')
       OR b.published_year = 0
);

INSERT INTO book_001_guard
SELECT 'links', NOT EXISTS (
    SELECT 1 FROM notes n LEFT JOIN users u ON u.id = n.user_id
    LEFT JOIN books b ON b.user_id = n.user_id AND b.id = n.book_id
    WHERE u.id IS NULL OR (n.book_id IS NOT NULL AND b.id IS NULL)
    UNION ALL
    SELECT 1 FROM themes t LEFT JOIN users u ON u.id = t.user_id WHERE u.id IS NULL
    UNION ALL
    SELECT 1 FROM book_authors ba LEFT JOIN books b ON b.id = ba.book_id
    LEFT JOIN authors a ON a.id = ba.author_id WHERE b.id IS NULL OR a.id IS NULL
    UNION ALL
    SELECT 1 FROM book_themes bt LEFT JOIN books b ON b.id = bt.book_id
    LEFT JOIN themes t ON t.id = bt.theme_id AND t.user_id = b.user_id WHERE t.id IS NULL
    UNION ALL
    SELECT 1 FROM note_themes nt LEFT JOIN notes n ON n.id = nt.note_id
    LEFT JOIN themes t ON t.id = nt.theme_id AND t.user_id = n.user_id WHERE t.id IS NULL
);
