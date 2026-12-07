import { createApp } from './app.js';
import { config, jwtSecret } from './config.js';
import { startConsumer } from './events.js';
import { handleEvent } from './handlers.js';
import { createMailer } from './mailer.js';
import { memoryRepository } from './repository/memory.js';
import { postgresRepository } from './repository/postgres.js';
import { SUBSCRIBED_EVENTS } from './templates.js';

jwtSecret(); // guardian: refuse to start without a strong secret

const repo = config.storage === 'postgres' ? postgresRepository(config.databaseUrl) : memoryRepository();
await repo.init();
const mailer = createMailer(config);

if (config.redisUrl) {
  await startConsumer({
    url: config.redisUrl,
    group: 'notification-service',
    types: SUBSCRIBED_EVENTS,
    handler: (event) => handleEvent({ repo, mailer }, event),
  });
}

createApp({ repo, mailer }).listen(config.port, () =>
  console.log(JSON.stringify({ msg: 'listening', service: 'notification-service', port: config.port })));
