CREATE TABLE notes (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id         BIGINT UNSIGNED NOT NULL,
    book_id         BIGINT UNSIGNED,          -- どの本に紐づくか（任意）
    location        VARCHAR(100),             -- ページ/章など（例: "p.120"）
    title           VARCHAR(200),             -- メモの見出し
    content         TEXT NOT NULL,            -- 学び・気づき・感情・引用
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_notes_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_notes_book
        FOREIGN KEY (book_id) REFERENCES books(id)
        ON DELETE SET NULL,

    INDEX idx_notes_user_created (user_id, created_at)
) ENGINE=InnoDB;