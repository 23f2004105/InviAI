// FormattedText - renders the small Markdown subset the AI advisor uses
// (headings, **bold**, *italic*, `code`, bullet/numbered lists, tables, rules).
// Builds React elements directly: no HTML injection.
'use client';

import React from 'react';

const INLINE = /(\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|`[^`]+`)/g;

function inline(text: string, keyPrefix: string): React.ReactNode[] {
  return text.split(INLINE).filter(Boolean).map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if ((part.startsWith('**') && part.endsWith('**')) || (part.startsWith('__') && part.endsWith('__'))) {
      return <strong key={key} className="font-semibold">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={key}>{part.slice(1, -1)}</em>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={key} className="px-1 rounded bg-black/10 dark:bg-white/10 text-xs">{part.slice(1, -1)}</code>;
    }
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

const BULLET = /^(\s*)[*\-•]\s+(.*)$/;
const NUMBERED = /^(\s*)(\d+)[.)]\s+(.*)$/;
const HEADING = /^#{1,6}\s+(.*)$/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_RULE = /^\s*\|?\s*:?-{3,}/;

export const FormattedText: React.FC<{ text: string }> = ({ text }) => {
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const key = `b${i}`;

    if (!line.trim()) { i++; continue; }

    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push(<hr key={key} className="my-2 border-gray-300 dark:border-gray-600" />);
      i++; continue;
    }

    const heading = line.match(HEADING);
    if (heading) {
      blocks.push(<p key={key} className="font-semibold mt-2">{inline(heading[1], key)}</p>);
      i++; continue;
    }

    if (TABLE_ROW.test(line)) {
      const rows: string[][] = [];
      while (i < lines.length && TABLE_ROW.test(lines[i])) {
        if (!TABLE_RULE.test(lines[i].replace(/\|/g, ' |'))) {
          rows.push(lines[i].trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()));
        }
        i++;
      }
      blocks.push(
        <div key={key} className="overflow-x-auto my-1">
          <table className="text-xs border-collapse">
            <tbody>
              {rows.map((cells, r) => (
                <tr key={r} className={r === 0 ? 'font-semibold' : ''}>
                  {cells.map((c, ci) => (
                    <td key={ci} className="border border-gray-300 dark:border-gray-600 px-2 py-1 align-top">
                      {inline(c, `${key}-${r}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    if (BULLET.test(line) || NUMBERED.test(line)) {
      const items: { indent: number; body: string; n?: string }[] = [];
      while (i < lines.length && (BULLET.test(lines[i]) || NUMBERED.test(lines[i]))) {
        const b = lines[i].match(BULLET);
        const n = lines[i].match(NUMBERED);
        if (n) items.push({ indent: n[1].length, n: n[2], body: n[3] });
        else if (b) items.push({ indent: b[1].length, body: b[2] });
        i++;
      }
      blocks.push(
        <ul key={key} className="my-1 space-y-0.5">
          {items.map((it, j) => (
            <li key={j} className="flex gap-1.5" style={{ paddingLeft: `${Math.min(it.indent, 8) * 0.5}rem` }}>
              <span className="flex-shrink-0">{it.n ? `${it.n}.` : '•'}</span>
              <span>{inline(it.body, `${key}-${j}`)}</span>
            </li>
          ))}
        </ul>
      );
      continue;
    }

    blocks.push(<p key={key} className="my-1">{inline(line, key)}</p>);
    i++;
  }

  return <div className="text-sm leading-relaxed">{blocks}</div>;
};
