import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { api, type Session } from '../api';
import { Markdown } from '../components/Markdown';
import { ErrorText } from '../components/Panel';
import { formatDate } from '../format';
import { useAction, useLoad } from '../hooks';
import type { AskResponse, ChatMessage, Citation, Conversation, ConversationSummary, DocumentFull } from '../types';

const CUSTOMER_PROMPTS = [
  'When does my policy end?',
  'What does my annual premium include?',
  'Who is the nominee on my policy?',
  'What ages can buy Health Shield?',
];
const STAFF_PROMPTS = [
  'Which products have a minimum premium?',
  'What is the sum insured range for Term Life Protect?',
  'Summarise the latest approval notice',
];

/** Splits "text [1] more [2]." into text and citation markers. */
function AnswerText({ text, citations, onCite }: { text: string; citations: Citation[]; onCite: (c: Citation) => void }) {
  const parts = text.split(/(\[\d{1,2}\])/g);
  return (
    <p className="answer-text">
      {parts.map((part, i) => {
        const m = part.match(/^\[(\d{1,2})\]$/);
        const cite = m ? citations.find((c) => c.n === Number(m[1])) : undefined;
        if (!cite) return <Fragment key={i}>{part}</Fragment>;
        return (
          <button key={i} type="button" className="cite" title={`${cite.title}, ${cite.section}`} onClick={() => onCite(cite)}>
            {cite.n}
          </button>
        );
      })}
    </p>
  );
}

function Feedback({ messageId }: { messageId: string }) {
  const [given, setGiven] = useState<'UP' | 'DOWN' | null>(null);
  const send = async (rating: 'UP' | 'DOWN') => {
    await api.post('/assistant/feedback', { message_id: messageId, rating });
    setGiven(rating);
  };
  if (given) return <span className="feedback-done">Thanks, your feedback was saved.</span>;
  return (
    <span className="feedback">
      <button type="button" className="text-button" onClick={() => void send('UP')}>Helpful</button>
      <button type="button" className="text-button" onClick={() => void send('DOWN')}>Not helpful</button>
    </span>
  );
}

export function AssistantPanel({ session }: { session: Session }) {
  const loadConversations = useCallback(() => api.get<ConversationSummary[]>('/assistant/conversations'), []);
  const conversations = useLoad(loadConversations, []);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState('');
  const [source, setSource] = useState<{ doc: DocumentFull; cite: Citation } | null>(null);
  const action = useAction();
  const endRef = useRef<HTMLDivElement>(null);
  const prompts = session.role === 'CUSTOMER' ? CUSTOMER_PROMPTS : STAFF_PROMPTS;

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' });
  }, [messages, action.busy]);

  async function openConversation(id: string) {
    const conv = await action.run(() => api.get<Conversation>(`/assistant/conversations/${id}`));
    if (conv) {
      setConversationId(conv.id);
      setMessages(conv.messages);
      setSource(null);
    }
  }

  function newConversation() {
    setConversationId(null);
    setMessages([]);
    setSource(null);
    action.setError(null);
  }

  async function ask(text: string) {
    const q = text.trim();
    if (q.length < 3 || action.busy) return;
    const now = new Date().toISOString();
    const pending: ChatMessage = { id: `local-${now}`, role: 'user', content: q, citations: [], grounded: null, created_at: now };
    setMessages((m) => [...m, pending]);
    setQuestion('');
    const r = await action.run(() => api.post<AskResponse>('/assistant/ask', { question: q, conversation_id: conversationId }));
    if (!r) {
      setMessages((m) => m.filter((x) => x.id !== pending.id));
      setQuestion(q);
      return;
    }
    setConversationId(r.conversation_id);
    setMessages((m) => [...m, { id: r.message_id, role: 'assistant', content: r.answer, citations: r.citations,
      grounded: r.grounded, created_at: new Date().toISOString() }]);
    void conversations.reload();
  }

  async function openSource(cite: Citation) {
    const doc = await action.run(() => api.get<DocumentFull>(`/documents/${cite.document_id}`));
    if (doc) setSource({ doc, cite });
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void ask(question);
  }

  return (
    <div className="assistant">
      <aside className="assistant-history" aria-label="Your conversations">
        <button type="button" className="secondary wide" onClick={newConversation}>New conversation</button>
        {conversations.data.length === 0 && <p className="hint">Your past questions will appear here.</p>}
        <ul>
          {conversations.data.map((c) => (
            <li key={c.id}>
              <button type="button" className={c.id === conversationId ? 'history-item current' : 'history-item'}
                onClick={() => void openConversation(c.id)}>
                <span>{c.title}</span>
                <small>{formatDate(c.updated_at)}</small>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section className="assistant-chat" aria-live="polite">
        <header className="assistant-head">
          <h2>Ask Acme</h2>
          <p>Answers come only from {session.role === 'CUSTOMER' ? 'your own documents and our product information' : 'the document library'}, with the source for every fact.</p>
        </header>

        <div className="thread">
          {messages.length === 0 && (
            <div className="starter">
              <p>Try one of these, or ask your own question.</p>
              <div className="starter-prompts">
                {prompts.map((p) => (
                  <button key={p} type="button" className="prompt" onClick={() => void ask(p)}>{p}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) =>
            m.role === 'user' ? (
              <div key={m.id} className="msg msg-user"><p>{m.content}</p></div>
            ) : (
              <article key={m.id} className={m.grounded ? 'msg msg-answer' : 'msg msg-answer not-found'}>
                <AnswerText text={m.content} citations={m.citations} onCite={(c) => void openSource(c)} />
                {m.citations.length > 0 && (
                  <ol className="sources">
                    {m.citations.map((c) => (
                      <li key={c.n} value={c.n}>
                        <button type="button" className="text-button" onClick={() => void openSource(c)}>
                          {c.title}, <em>{c.section}</em>
                        </button>
                      </li>
                    ))}
                  </ol>
                )}
                {!m.id.startsWith('local-') && <Feedback messageId={m.id} />}
              </article>
            ),
          )}
          {action.busy && <div className="msg msg-answer thinking"><span className="dots" aria-label="Searching your documents" /></div>}
          <div ref={endRef} />
        </div>

        <ErrorText error={action.error} />
        <form className="composer" onSubmit={submit}>
          <label className="visually-hidden" htmlFor="question">Your question</label>
          <textarea id="question" rows={2} maxLength={1000} placeholder="Ask about your policy, premium or cover"
            value={question} onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void ask(question); } }} />
          <button disabled={action.busy || question.trim().length < 3}>Ask</button>
        </form>
        <p className="disclaimer">The assistant can be incomplete. For claims, cancellations or anything you need to rely on, contact Acme support.</p>
      </section>

      {source && (
        <aside className="source-view" aria-label="Source document">
          <div className="source-head">
            <span className="cite static">{source.cite.n}</span>
            <div>
              <strong>{source.doc.title}</strong>
              <small>Quoted section: {source.cite.section}</small>
            </div>
            <button type="button" className="text-button" onClick={() => setSource(null)}>Close</button>
          </div>
          <Markdown source={source.doc.content_markdown} highlight={source.cite.section.replace(/ \(part \d+\)$/, '')} />
        </aside>
      )}
    </div>
  );
}
