import { useCallback } from 'react';
import { api } from '../api';
import { Empty, ErrorText, Panel } from '../components/Panel';
import { formatDate } from '../format';
import { useLoad } from '../hooks';
import type { Notification } from '../types';

export function NotificationsPanel() {
  const load = useCallback(() => api.get<Notification[]>('/notifications/me'), []);
  const { data, error, reload } = useLoad(load, []);
  const markRead = async (id: string) => {
    await api.post(`/notifications/${id}/read`);
    await reload();
  };
  return (
    <Panel title="Notifications" actions={<button className="secondary" onClick={() => void reload()}>Refresh</button>}>
      <ErrorText error={error} />
      {data.length === 0 && <Empty>No notifications yet.</Empty>}
      <ul className="list">
        {data.map((n) => (
          <li key={n.id} className={n.read_at ? 'read' : 'unread'}>
            <div>
              <strong>{n.subject}</strong>
              <p>{n.body}</p>
              <small>
                {formatDate(n.created_at)} · {n.source === 'ADMIN' ? 'From Acme' : 'Policy update'}
              </small>
            </div>
            {!n.read_at && (
              <button className="secondary" onClick={() => void markRead(n.id)}>
                Mark read
              </button>
            )}
          </li>
        ))}
      </ul>
    </Panel>
  );
}
