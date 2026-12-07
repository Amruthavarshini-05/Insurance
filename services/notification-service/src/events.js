import os from 'node:os';
import { createClient } from 'redis';

const STREAM = 'insurance.events';
const DLQ = 'insurance.events.dlq';

/** Redis Streams consumer (same envelope and semantics as libs/py-common events.py). */
export async function startConsumer({ url, group, types, handler }) {
  const client = createClient({ url });
  client.on('error', (err) => console.log(JSON.stringify({ msg: 'redis.error', error: err.message })));
  await client.connect();
  try {
    await client.xGroupCreate(STREAM, group, '0', { MKSTREAM: true });
  } catch (err) {
    if (!String(err.message).includes('BUSYGROUP')) throw err;
  }
  const consumer = `${os.hostname()}-${process.pid}`;
  let running = true;

  (async () => {
    while (running) {
      try {
        const batches = await client.xReadGroup(group, consumer, { key: STREAM, id: '>' }, { COUNT: 10, BLOCK: 2000 });
        for (const batch of batches ?? []) {
          for (const { id, message } of batch.messages) {
            try {
              const event = JSON.parse(message.event);
              if (types.includes(event.type)) await handler(event);
            } catch (err) {
              console.log(JSON.stringify({ msg: 'event.handler_failed', id, error: err.message }));
              await client.xAdd(DLQ, '*', { group, error: String(err.message), event: message.event ?? '' });
            } finally {
              await client.xAck(STREAM, group, id);
            }
          }
        }
      } catch (err) {
        console.log(JSON.stringify({ msg: 'event.consumer_error', error: err.message }));
        await new Promise((r) => setTimeout(r, 2000));
      }
    }
  })();

  return { stop: async () => { running = false; await client.quit(); } };
}
