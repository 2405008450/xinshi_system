CREATE TABLE IF NOT EXISTS chat_discussion_delivery (
    message_id bigint PRIMARY KEY REFERENCES chat_discussion_message(id) ON DELETE CASCADE,
    recipient_ids json NOT NULL,
    available_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_discussion_delivery_due
    ON chat_discussion_delivery (available_at, message_id);
