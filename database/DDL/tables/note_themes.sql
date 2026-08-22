CREATE TABLE note_themes (
    note_id     BIGINT UNSIGNED NOT NULL,
    theme_id    BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (note_id, theme_id),
    CONSTRAINT fk_nt_note
        FOREIGN KEY (note_id) REFERENCES notes(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_nt_theme
        FOREIGN KEY (theme_id) REFERENCES themes(id)
        ON DELETE CASCADE
) ENGINE=InnoDB;