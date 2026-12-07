/** In-memory repository (tests / local dev). Same interface as postgres.js. */
export function memoryRepository() {
  const recipients = new Map();
  const notifications = [];
  return {
    async init() {},
    async upsertRecipient(r) {
      recipients.set(r.user_id, { ...r });
    },
    async getRecipient(userId) {
      return recipients.get(userId) ?? null;
    },
    async listCustomerRecipients() {
      return [...recipients.values()].filter((r) => r.role === 'CUSTOMER');
    },
    async existsForEvent(sourceEventId, userId) {
      return notifications.some((n) => n.source_event_id === sourceEventId && n.recipient_user_id === userId);
    },
    async insert(n) {
      notifications.push({ ...n });
      return n;
    },
    async updateEmailStatus(id, status) {
      const n = notifications.find((x) => x.id === id);
      if (n) n.email_status = status;
    },
    async listForUser(userId) {
      return notifications.filter((n) => n.recipient_user_id === userId && n.in_app).sort(byNewest);
    },
    async listAll(limit = 200) {
      return [...notifications].sort(byNewest).slice(0, limit);
    },
    async markRead(id, userId) {
      const n = notifications.find((x) => x.id === id && x.recipient_user_id === userId);
      if (!n) return null;
      n.read_at = n.read_at ?? new Date().toISOString();
      return n;
    },
  };
}

const byNewest = (a, b) => (a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : 0);
