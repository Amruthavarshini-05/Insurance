import nodemailer from 'nodemailer';

export function createMailer(cfg) {
  if (cfg.emailMode === 'smtp') {
    const transport = nodemailer.createTransport({ host: cfg.smtp.host, port: cfg.smtp.port, secure: false });
    return { send: ({ to, subject, text }) => transport.sendMail({ from: cfg.smtp.from, to, subject, text }) };
  }
  // log mode: never print the address
  return {
    send: async ({ subject }) => console.log(JSON.stringify({ msg: 'email.logged', subject })),
  };
}

export function memoryMailer({ fail = false } = {}) {
  const sent = [];
  return {
    sent,
    send: async (mail) => {
      if (fail) throw new Error('SMTP unavailable');
      sent.push(mail);
    },
  };
}
