export function jwtSecret() {
  const secret = process.env.JWT_SECRET ?? '';
  if (secret.length < 32) {
    throw new Error('JWT_SECRET must be set in the environment and be at least 32 characters');
  }
  return secret;
}

export const config = {
  port: Number(process.env.PORT ?? 8006),
  storage: process.env.STORAGE ?? (process.env.DATABASE_URL ? 'postgres' : 'memory'),
  databaseUrl: process.env.DATABASE_URL,
  redisUrl: process.env.REDIS_URL,
  emailMode: process.env.EMAIL_MODE ?? 'log',
  smtp: {
    host: process.env.SMTP_HOST ?? 'localhost',
    port: Number(process.env.SMTP_PORT ?? 1025),
    from: process.env.SMTP_FROM ?? 'Acme Insurance <no-reply@acme-insurance.example>',
  },
};
