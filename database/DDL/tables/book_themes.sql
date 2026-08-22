CREATE TABLE book_themes (
    book_id     BIGINT UNSIGNED NOT NULL,
    theme_id    BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (book_id, theme_id),
    CONSTRAINT fk_bt_book
        FOREIGN KEY (book_id) REFERENCES books(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_bt_theme
        FOREIGN KEY (theme_id) REFERENCES themes(id)
        ON DELETE CASCADE
) ENGINE=InnoDB;