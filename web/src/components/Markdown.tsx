/** Safe Markdown view for generated and uploaded documents: text nodes only (no HTML injection).
 *  `highlight` marks the section a citation points to. */
export function Markdown({ source, highlight }: { source: string; highlight?: string }) {
  const body = source.startsWith('---\n') ? source.split('---\n').slice(2).join('---\n') : source;
  const lines = body.split('\n');
  let section = '';
  return (
    <div className="document">
      {lines.map((line, i) => {
        if (line.startsWith('## ')) section = line.slice(3).trim();
        const marked = Boolean(highlight) && section === highlight;
        const cls = marked ? 'marked' : undefined;
        if (line.startsWith('# ')) return <h3 key={i}>{line.slice(2)}</h3>;
        if (line.startsWith('## ')) return <h4 key={i} className={cls}>{line.slice(3)}</h4>;
        if (line.startsWith('- ')) return <li key={i} className={cls}>{line.slice(2)}</li>;
        if (/^\|[-|\s]+\|$/.test(line)) return null;
        if (line.startsWith('|')) {
          const cells = line.split('|').slice(1, -1).map((c) => c.trim());
          return (
            <div key={i} className={marked ? 'doc-row marked' : 'doc-row'}>
              {cells.map((c, j) => (
                <span key={j}>{c}</span>
              ))}
            </div>
          );
        }
        return line.trim() ? <p key={i} className={cls}>{line}</p> : null;
      })}
    </div>
  );
}
