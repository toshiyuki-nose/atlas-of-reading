CREATE TABLE themes (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT UNSIGNED NOT NULL,
    name        VARCHAR(200) NOT NULL,      -- 例：気候変動、教育、自己理解
    description TEXT,
    color       VARCHAR(20),                -- UI用（任意）
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_themes_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE,
    UNIQUE KEY uk_themes_user_name (user_id, name)
) ENGINE=InnoDB;