import pg from 'pg';

const SCHEMA = `
CREATE TABLE IF NOT EXISTS recipients (
  user_id    VARCHAR(64) PRIMARY KEY,
  email      VARCHAR(254) NOT NULL,
  full_name  VARCHAR(120),
  role       VARCHAR(16) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS notifications (
  id                VARCHAR(32) PRIMARY KEY,
  batch_id          VARCHAR(32) NOT NULL,
  recipient_user_id VARCHAR(64) NOT NULL,
  recipient_email   VARCHAR(254),
  subject           VARCHAR(150) NOT NULL,
  body              TEXT NOT NULL,
  source            VARCHAR(8) NOT NULL,
  event_type        VARCHAR(48),
  source_event_id   VARCHAR(64),
  in_app            BOOLEAN NOT NULL,
  email_status      VARCHAR(16) NOT NULL,
  created_at        TIMESTAMPTZ NOT NULL,
  read_at           TIMESTAMPTZ,
  UNIQUE (source_event_id, recipient_user_id)
);
CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications (recipient_user_id, created_at DESC);
`;

export function postgresRepository(connectionString) {
  const pool = new pg.Pool({ connectionString, max: 10 });
  const one = async (sql, params) => (await pool.query(sql, params)).rows[0] ?? null;
  const many = async (sql, params) => (await pool.query(sql, params)).rows;
  return {
    async init() {
      await pool.query(SCHEMA);
    },
    async upsertRecipient(r) {
      await pool.query(
        `INSERT INTO recipients (user_id, email, full_name, role) VALUES ($1, $2, $3, $4)
         ON CONFLICT (user_id) DO UPDATE SET email = EXCLUDED.email, full_name = EXCLUDED.full_name, role = EXCLUDED.role`,
        [r.user_id, r.email, r.full_name, r.role],
      );
    },
    getRecipient: (userId) => one('SELECT * FROM recipients WHERE user_id = $1', [userId]),
    listCustomerRecipients: () => many(`SELECT * FROM recipients WHERE role = 'CUSTOMER'`),
    async existsForEvent(sourceEventId, userId) {
      return Boolean(await one(
        'SELECT 1 FROM notifications WHERE source_event_id = $1 AND recipient_user_id = $2', [sourceEventId, userId]));
    },
    async insert(n) {
      await pool.query(
        `INSERT INTO notifications (id, batch_id, recipient_user_id, recipient_email, subject, body, source, event_type,
           source_event_id, in_app, email_status, created_at, read_at)
         VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13) ON CONFLICT DO NOTHING`,
        [n.id, n.batch_id, n.recipient_user_id, n.recipient_email, n.subject, n.body, n.source, n.event_type,
          n.source_event_id, n.in_app, n.email_status, n.created_at, n.read_at],
      );
      return n;
    },
    async updateEmailStatus(id, status) {
      await pool.query('UPDATE notifications SET email_status = $2 WHERE id = $1', [id, status]);
    },
    listForUser: (userId) =>
      many('SELECT * FROM notifications WHERE recipient_user_id = $1 AND in_app ORDER BY created_at DESC LIMIT 200',
        [userId]),
    listAll: (limit = 200) => many('SELECT * FROM notifications ORDER BY created_at DESC LIMIT $1', [limit]),
    markRead: (id, userId) =>
      one(`UPDATE notifications SET read_at = COALESCE(read_at, now())
           WHERE id = $1 AND recipient_user_id = $2 RETURNING *`, [id, userId]),
  };
}
