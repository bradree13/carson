import { Fragment, KeyboardEvent, ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Beer,
  BookOpen,
  FlaskConical,
  Loader2,
  MessageSquare,
  Package,
  Plus,
  Send,
  Sparkles,
  Square,
  Trash2,
} from 'lucide-react';
import {
  api,
  ChatFocusSource,
  ChatMessage,
  ChatSessionDetail,
  streamChatMessage,
} from '../api/client';

const STARTER_PROMPTS = [
  {
    label: 'Alternate Ingredients',
    prompt:
      'Look at my recipes and current inventory — where am I short on ingredients, and what alternate malts, hops, or yeasts I already have on hand would make the cleanest substitutes?',
  },
  {
    label: 'What Can I Brew Today?',
    prompt:
      'Which beers from My Recipes or my Recipe Library can I brew right now using only what I have in stock in my inventory?',
  },
  {
    label: 'Hop Swap Ideas',
    prompt:
      'Review the hops I have in my freezer and suggest good hop substitution options for my hop-forward recipes, accounting for AA% and aroma profile.',
  },
  {
    label: 'Pick From Library',
    prompt:
      'Look through my Recipe Library and recommend 2–3 recipes that closely match my current base malts, specialty grains, and yeast on hand.',
  },
];

function renderInline(text: string): ReactNode[] {
  const tokens: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let last = 0;
  let idx = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) {
      tokens.push(<Fragment key={idx++}>{text.slice(last, match.index)}</Fragment>);
    }
    const raw = match[0];
    if (raw.startsWith('**') && raw.endsWith('**')) {
      tokens.push(
        <strong key={idx++} className="font-semibold text-malt-100">
          {raw.slice(2, -2)}
        </strong>,
      );
    } else if (raw.startsWith('`') && raw.endsWith('`')) {
      tokens.push(
        <code
          key={idx++}
          className="px-1.5 py-0.5 rounded bg-malt-800 border border-malt-700 text-amber-300 text-[0.85em] font-mono"
        >
          {raw.slice(1, -1)}
        </code>,
      );
    } else if (raw.startsWith('*') && raw.endsWith('*')) {
      tokens.push(
        <em key={idx++} className="italic text-malt-200">
          {raw.slice(1, -1)}
        </em>,
      );
    }
    last = match.index + raw.length;
  }
  if (last < text.length) {
    tokens.push(<Fragment key={idx++}>{text.slice(last)}</Fragment>);
  }
  return tokens;
}

function MarkdownContent({ content }: { content: string }) {
  const blocks = useMemo(() => {
    const lines = content.replace(/\r\n/g, '\n').split('\n');
    const out: ReactNode[] = [];
    let i = 0;
    let key = 0;

    while (i < lines.length) {
      const line = lines[i];

      // Fenced code block
      if (line.trim().startsWith('```')) {
        const codeLines: string[] = [];
        i++;
        while (i < lines.length && !lines[i].trim().startsWith('```')) {
          codeLines.push(lines[i]);
          i++;
        }
        i++; // skip closing ```
        out.push(
          <pre
            key={key++}
            className="my-2 p-3 rounded-xl bg-malt-950 border border-malt-800 overflow-x-auto text-xs font-mono text-malt-200"
          >
            <code>{codeLines.join('\n')}</code>
          </pre>,
        );
        continue;
      }

      // Markdown table
      if (
        line.includes('|') &&
        i + 1 < lines.length &&
        /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])
      ) {
        const parseRow = (r: string) =>
          r
            .trim()
            .replace(/^\|/, '')
            .replace(/\|$/, '')
            .split('|')
            .map((c) => c.trim());
        const headers = parseRow(line);
        i += 2;
        const rows: string[][] = [];
        while (i < lines.length && lines[i].includes('|') && lines[i].trim() !== '') {
          rows.push(parseRow(lines[i]));
          i++;
        }
        out.push(
          <div key={key++} className="my-2 overflow-x-auto rounded-xl border border-malt-800">
            <table className="w-full text-xs text-left border-collapse">
              <thead className="bg-malt-800/80 text-malt-200">
                <tr>
                  {headers.map((h, hi) => (
                    <th key={hi} className="px-3 py-2 font-semibold border-b border-malt-700">
                      {renderInline(h)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-malt-800/80">
                {rows.map((r, ri) => (
                  <tr key={ri} className="bg-malt-900/50">
                    {headers.map((_, ci) => (
                      <td key={ci} className="px-3 py-2 text-malt-300 align-top">
                        {renderInline(r[ci] ?? '')}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>,
        );
        continue;
      }

      // Headings
      const heading = /^(#{1,3})\s+(.+)$/.exec(line.trim());
      if (heading) {
        const level = heading[1].length;
        const cls =
          level === 1
            ? 'text-base font-bold text-amber-300 mt-3 mb-1.5'
            : level === 2
              ? 'text-sm font-bold text-amber-300 mt-3 mb-1'
              : 'text-sm font-semibold text-malt-100 mt-2.5 mb-1';
        out.push(
          <div key={key++} className={cls}>
            {renderInline(heading[2])}
          </div>,
        );
        i++;
        continue;
      }

      // Unordered list
      if (/^\s*[-*•]\s+/.test(line)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*•]\s+/, ''));
          i++;
        }
        out.push(
          <ul key={key++} className="my-1.5 pl-5 space-y-1 list-disc text-malt-200">
            {items.map((it, idx) => (
              <li key={idx} className="leading-relaxed">
                {renderInline(it)}
              </li>
            ))}
          </ul>,
        );
        continue;
      }

      // Ordered list
      if (/^\s*\d+[.)]\s+/.test(line)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ''));
          i++;
        }
        out.push(
          <ol key={key++} className="my-1.5 pl-5 space-y-1 list-decimal text-malt-200">
            {items.map((it, idx) => (
              <li key={idx} className="leading-relaxed">
                {renderInline(it)}
              </li>
            ))}
          </ol>,
        );
        continue;
      }

      // Horizontal rule
      if (/^\s*---+\s*$/.test(line)) {
        out.push(<hr key={key++} className="my-2.5 border-malt-800" />);
        i++;
        continue;
      }

      // Blank line
      if (line.trim() === '') {
        i++;
        continue;
      }

      // Regular paragraph
      const paraLines: string[] = [];
      while (
        i < lines.length &&
        lines[i].trim() !== '' &&
        !lines[i].trim().startsWith('```') &&
        !/^(#{1,3})\s+/.test(lines[i].trim()) &&
        !/^\s*[-*•]\s+/.test(lines[i]) &&
        !/^\s*\d+[.)]\s+/.test(lines[i])
      ) {
        paraLines.push(lines[i]);
        i++;
      }
      out.push(
        <p key={key++} className="my-1.5 leading-relaxed text-malt-200 whitespace-pre-wrap">
          {renderInline(paraLines.join('\n'))}
        </p>,
      );
    }

    return out;
  }, [content]);

  return <div className="text-sm">{blocks}</div>;
}

function formatShortTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });
  } catch {
    return '';
  }
}

export function AskCarsonPage() {
  const qc = useQueryClient();

  const { data: status } = useQuery({
    queryKey: ['chat-status'],
    queryFn: api.getChatStatus,
  });
  const { data: sessions = [], isLoading: sessionsLoading } = useQuery({
    queryKey: ['chat-sessions'],
    queryFn: api.listChatSessions,
  });
  const { data: myRecipes = [] } = useQuery({
    queryKey: ['recipes'],
    queryFn: () => api.listRecipes(),
  });
  const { data: libraryRecipes = [] } = useQuery({
    queryKey: ['library'],
    queryFn: () => api.listLibrary(),
  });

  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [focusValue, setFocusValue] = useState<string>(''); // '' | 'recipe:<id>' | 'library:<id>'
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [streamingReply, setStreamingReply] = useState('');
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<ChatMessage | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  // Auto-select most recent session on initial load if none selected
  useEffect(() => {
    if (!activeSessionId && sessions.length > 0 && !streaming) {
      setActiveSessionId(sessions[0].id);
    }
  }, [sessions, activeSessionId, streaming]);

  const { data: sessionDetail } = useQuery<ChatSessionDetail>({
    queryKey: ['chat-session', activeSessionId],
    queryFn: () => api.getChatSession(activeSessionId!),
    enabled: Boolean(activeSessionId),
  });

  // Sync focus dropdown when switching sessions
  useEffect(() => {
    if (!activeSessionId) {
      return;
    }
    if (sessionDetail?.id === activeSessionId) {
      if (sessionDetail.focus_source && sessionDetail.focus_recipe_id) {
        setFocusValue(`${sessionDetail.focus_source}:${sessionDetail.focus_recipe_id}`);
      } else {
        setFocusValue('');
      }
    }
  }, [activeSessionId, sessionDetail]);

  const displayedMessages = useMemo(() => {
    const base = sessionDetail?.id === activeSessionId ? sessionDetail.messages : [];
    if (!optimisticUserMsg) return base;
    if (base.some((m) => m.id === optimisticUserMsg.id)) return base;
    return [...base, optimisticUserMsg];
  }, [sessionDetail, activeSessionId, optimisticUserMsg]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [displayedMessages.length, streamingReply, streaming]);

  const parseFocus = (val: string): { focus_source: ChatFocusSource | null; focus_recipe_id: string | null } => {
    if (!val) return { focus_source: null, focus_recipe_id: null };
    const [src, id] = val.split(':', 2);
    if ((src === 'recipe' || src === 'library') && id) {
      return { focus_source: src, focus_recipe_id: id };
    }
    return { focus_source: null, focus_recipe_id: null };
  };

  const createSessionMut = useMutation({
    mutationFn: (payload?: { focus_source?: ChatFocusSource | null; focus_recipe_id?: string | null }) =>
      api.createChatSession(payload),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ['chat-sessions'] });
      qc.setQueryData(['chat-session', created.id], created);
      setActiveSessionId(created.id);
      setErrorMsg(null);
      setOptimisticUserMsg(null);
      setStreamingReply('');
      setTimeout(() => textareaRef.current?.focus(), 50);
    },
  });

  const deleteSessionMut = useMutation({
    mutationFn: (id: string) => api.deleteChatSession(id),
    onSuccess: (_, deletedId) => {
      qc.invalidateQueries({ queryKey: ['chat-sessions'] });
      qc.removeQueries({ queryKey: ['chat-session', deletedId] });
      if (activeSessionId === deletedId) {
        const remaining = sessions.filter((s) => s.id !== deletedId);
        setActiveSessionId(remaining.length > 0 ? remaining[0].id : null);
        if (remaining.length === 0) setFocusValue('');
      }
    },
  });

  const handleFocusChange = async (newVal: string) => {
    setFocusValue(newVal);
    if (!activeSessionId) return;
    const parsed = parseFocus(newVal);
    try {
      await api.updateChatSession(
        activeSessionId,
        parsed.focus_source && parsed.focus_recipe_id
          ? { focus_source: parsed.focus_source, focus_recipe_id: parsed.focus_recipe_id }
          : { clear_focus: true },
      );
      qc.invalidateQueries({ queryKey: ['chat-sessions'] });
      qc.invalidateQueries({ queryKey: ['chat-session', activeSessionId] });
    } catch {
      // ignore focus update failure silently
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
  };

  const handleSend = async (overridePrompt?: string) => {
    const question = (overridePrompt ?? input).trim();
    if (!question || streaming) return;

    setErrorMsg(null);
    const { focus_source, focus_recipe_id } = parseFocus(focusValue);

    let targetSessionId = activeSessionId;
    if (!targetSessionId) {
      try {
        const created = await api.createChatSession({
          focus_source,
          focus_recipe_id,
        });
        targetSessionId = created.id;
        qc.setQueryData(['chat-session', created.id], created);
        setActiveSessionId(created.id);
        qc.invalidateQueries({ queryKey: ['chat-sessions'] });
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to start conversation.');
        return;
      }
    }

    if (!overridePrompt) setInput('');
    const tempUserMsg: ChatMessage = {
      id: `temp-${Date.now()}`,
      session_id: targetSessionId,
      role: 'user',
      content: question,
      created_at: new Date().toISOString(),
    };
    setOptimisticUserMsg(tempUserMsg);
    setStreamingReply('');
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChatMessage(
        targetSessionId,
        {
          content: question,
          focus_source,
          focus_recipe_id,
        },
        {
          onStart: (data) => {
            if (data.user_message) {
              setOptimisticUserMsg(data.user_message);
            }
          },
          onDelta: (chunk) => {
            setStreamingReply((prev) => prev + chunk);
          },
          onDone: (data) => {
            setStreaming(false);
            setStreamingReply('');
            setOptimisticUserMsg(null);
            qc.setQueryData<ChatSessionDetail | undefined>(
              ['chat-session', targetSessionId],
              (prev) => {
                const prior = (prev?.messages ?? []).filter(
                  (m) => m.id !== data.user_message.id && m.id !== data.assistant_message.id,
                );
                return {
                  ...data.session,
                  messages: [...prior, data.user_message, data.assistant_message],
                };
              },
            );
            qc.invalidateQueries({ queryKey: ['chat-sessions'] });
          },
          onError: (detail) => {
            setErrorMsg(detail);
            setStreaming(false);
            setStreamingReply('');
            setOptimisticUserMsg(null);
            qc.invalidateQueries({ queryKey: ['chat-session', targetSessionId] });
          },
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as Error)?.name === 'AbortError') {
        setErrorMsg('Response stopped.');
      } else {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to contact Antigravity.');
      }
      setStreaming(false);
      setStreamingReply('');
      setOptimisticUserMsg(null);
      qc.invalidateQueries({ queryKey: ['chat-session', targetSessionId] });
    } finally {
      abortRef.current = null;
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const counts = status?.context_counts;

  return (
    <div className="flex flex-col h-[calc(100vh-8.5rem)] md:h-[calc(100vh-3.5rem)] gap-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 shrink-0">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight">Ask Carson</h1>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${
                status?.available
                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                  : 'bg-rose-500/15 text-rose-300 border-rose-500/30'
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  status?.available ? 'bg-emerald-400' : 'bg-rose-400'
                }`}
              />
              {status?.available ? 'Antigravity Ready' : 'Antigravity Offline'}
            </span>
          </div>
          <p className="text-sm text-malt-400">
            Ask brewing questions, compare recipes, or get inventory-first ingredient substitutions
          </p>
        </div>

        {/* Live Brewery Context Pills */}
        {counts && (
          <div className="flex flex-wrap items-center gap-2 text-xs text-malt-300">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-malt-900 border border-malt-800">
              <FlaskConical className="w-3.5 h-3.5 text-amber-400" />
              {counts.recipes} Recipes
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-malt-900 border border-malt-800">
              <Package className="w-3.5 h-3.5 text-emerald-400" />
              {counts.inventory} Inventory
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-malt-900 border border-malt-800">
              <BookOpen className="w-3.5 h-3.5 text-sky-400" />
              {counts.library} Library
            </span>
          </div>
        )}
      </div>

      {status && !status.available && (
        <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-sm flex items-start gap-2.5 shrink-0">
          <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold">Antigravity CLI is not available</div>
            <div className="text-xs text-rose-200/80 mt-0.5">
              {status.error || 'Ensure the local agy CLI is installed and accessible on PATH.'}
            </div>
          </div>
        </div>
      )}

      {/* Main Split Chat Workspace */}
      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[260px_1fr] gap-4">
        {/* Desktop Conversation Sidebar */}
        <aside className="hidden lg:flex flex-col bg-malt-900 border border-malt-800 rounded-2xl overflow-hidden min-h-0">
          <div className="p-3 border-b border-malt-800">
            <button
              type="button"
              onClick={() => createSessionMut.mutate({})}
              disabled={createSessionMut.isPending || streaming}
              className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-malt-950 font-semibold text-sm transition-colors cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              New Chat
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {sessionsLoading ? (
              <div className="p-4 text-xs text-malt-500 text-center">Loading conversations…</div>
            ) : sessions.length === 0 ? (
              <div className="p-4 text-xs text-malt-500 text-center">
                No conversations yet. Ask Carson anything about your beers!
              </div>
            ) : (
              sessions.map((s) => {
                const isActive = s.id === activeSessionId;
                return (
                  <div
                    key={s.id}
                    className={`group flex items-start gap-2 p-2.5 rounded-xl transition-colors cursor-pointer ${
                      isActive
                        ? 'bg-amber-500/15 border border-amber-500/30 text-amber-100'
                        : 'hover:bg-malt-800/70 text-malt-300 border border-transparent'
                    }`}
                    onClick={() => {
                      if (!streaming) {
                        setActiveSessionId(s.id);
                        setErrorMsg(null);
                      }
                    }}
                  >
                    <MessageSquare className="w-4 h-4 shrink-0 mt-0.5 text-amber-400/80" />
                    <div className="flex-1 min-w-0">
                      <div className="text-xs font-semibold truncate">{s.title}</div>
                      {s.focus_recipe_name && (
                        <div className="text-[11px] text-amber-400/90 truncate mt-0.5">
                          Focus: {s.focus_recipe_name}
                        </div>
                      )}
                      <div className="text-[11px] text-malt-500 mt-0.5">
                        {formatShortTime(s.updated_at)}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        if (!streaming) deleteSessionMut.mutate(s.id);
                      }}
                      title="Delete conversation"
                      aria-label={`Delete ${s.title}`}
                      className="opacity-0 group-hover:opacity-100 p-1 rounded-lg text-malt-500 hover:text-rose-400 hover:bg-rose-500/10 transition-all cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </aside>

        {/* Main Chat Window */}
        <section className="flex flex-col bg-malt-900 border border-malt-800 rounded-2xl overflow-hidden min-h-0">
          {/* Chat Top Bar (Mobile Session Switcher + Focus Recipe Selector) */}
          <div className="px-4 py-3 border-b border-malt-800 flex flex-wrap items-center justify-between gap-2.5 bg-malt-900/90 shrink-0">
            <div className="flex items-center gap-2 lg:hidden flex-1 min-w-[160px]">
              <select
                value={activeSessionId ?? ''}
                onChange={(e) => {
                  if (!streaming) {
                    setActiveSessionId(e.target.value || null);
                    setErrorMsg(null);
                  }
                }}
                aria-label="Conversation"
                className="flex-1 min-w-0 bg-malt-950 border border-malt-700 rounded-lg px-2.5 py-2 text-xs text-malt-100"
              >
                {sessions.length === 0 && <option value="">New Conversation</option>}
                {sessions.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => createSessionMut.mutate({})}
                disabled={streaming}
                title="New Chat"
                className="p-2 rounded-lg bg-amber-500 text-malt-950 hover:bg-amber-400 disabled:opacity-50"
              >
                <Plus className="w-4 h-4" />
              </button>
              {activeSessionId && (
                <button
                  type="button"
                  onClick={() => !streaming && deleteSessionMut.mutate(activeSessionId)}
                  disabled={streaming}
                  title="Delete conversation"
                  className="p-2 rounded-lg bg-malt-800 text-malt-400 hover:text-rose-400 disabled:opacity-50"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>

            <div className="flex items-center gap-2 flex-1 sm:flex-initial">
              <label
                htmlFor="focus-recipe-select"
                className="text-xs font-medium text-malt-400 shrink-0"
              >
                Focus Recipe:
              </label>
              <select
                id="focus-recipe-select"
                value={focusValue}
                onChange={(e) => handleFocusChange(e.target.value)}
                disabled={streaming}
                className="bg-malt-950 border border-malt-700 rounded-lg px-2.5 py-1.5 text-xs text-malt-100 max-w-[260px] sm:max-w-[320px] truncate"
              >
                <option value="">All Brewery Data (Recipes + Inventory + Library)</option>
                {myRecipes.length > 0 && (
                  <optgroup label="My Recipes">
                    {myRecipes.map((r) => (
                      <option key={`recipe:${r.id}`} value={`recipe:${r.id}`}>
                        {r.name}
                      </option>
                    ))}
                  </optgroup>
                )}
                {libraryRecipes.length > 0 && (
                  <optgroup label="Recipe Library">
                    {libraryRecipes.map((r) => (
                      <option key={`library:${r.id}`} value={`library:${r.id}`}>
                        {r.name}
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
            </div>
          </div>

          {/* Messages Transcript */}
          <div className="flex-1 overflow-y-auto px-4 py-5 space-y-4">
            {displayedMessages.length === 0 && !streaming ? (
              <div className="max-w-2xl mx-auto py-6 text-center space-y-6">
                <div className="inline-flex w-14 h-14 rounded-2xl bg-amber-500/15 border border-amber-500/30 items-center justify-center text-amber-400">
                  <Beer className="w-7 h-7" />
                </div>
                <div className="space-y-1.5">
                  <h2 className="text-lg font-bold text-malt-100">
                    What are we brewing today?
                  </h2>
                  <p className="text-sm text-malt-400 max-w-lg mx-auto">
                    Carson can read your live <span className="text-malt-200">My Recipes</span>,{' '}
                    <span className="text-malt-200">Inventory</span>, and{' '}
                    <span className="text-malt-200">Recipe Library</span> via Antigravity to
                    suggest ingredient substitutes, compare recipes, and dial in your next brew day.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                  {STARTER_PROMPTS.map((item) => (
                    <button
                      key={item.label}
                      type="button"
                      disabled={status?.available === false}
                      onClick={() => handleSend(item.prompt)}
                      className="p-3.5 rounded-xl bg-malt-950/70 hover:bg-malt-800/80 border border-malt-800 hover:border-amber-500/40 transition-colors text-left space-y-1 disabled:opacity-50 cursor-pointer"
                    >
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                        <Sparkles className="w-3.5 h-3.5" />
                        {item.label}
                      </div>
                      <div className="text-xs text-malt-400 line-clamp-2">{item.prompt}</div>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {displayedMessages.map((msg) => {
                  const isUser = msg.role === 'user';
                  return (
                    <div
                      key={msg.id}
                      className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
                    >
                      <div
                        className={`max-w-[88%] sm:max-w-[80%] rounded-2xl px-4 py-3 ${
                          isUser
                            ? 'bg-amber-500/15 border border-amber-500/35 text-malt-100'
                            : 'bg-malt-950/80 border border-malt-800 text-malt-200'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-3 mb-1">
                          <span
                            className={`text-[11px] font-semibold uppercase tracking-wide ${
                              isUser ? 'text-amber-300' : 'text-emerald-400'
                            }`}
                          >
                            {isUser ? 'You' : 'Carson'}
                          </span>
                          <span className="text-[10px] text-malt-500">
                            {formatShortTime(msg.created_at)}
                          </span>
                        </div>
                        {isUser ? (
                          <div className="text-sm leading-relaxed whitespace-pre-wrap text-malt-100">
                            {msg.content}
                          </div>
                        ) : (
                          <MarkdownContent content={msg.content} />
                        )}
                      </div>
                    </div>
                  );
                })}

                {streaming && (
                  <div className="flex justify-start">
                    <div className="max-w-[88%] sm:max-w-[80%] rounded-2xl px-4 py-3 bg-malt-950/80 border border-amber-500/30 text-malt-200">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-[11px] font-semibold uppercase tracking-wide text-emerald-400">
                          Carson
                        </span>
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-400" />
                      </div>
                      {streamingReply ? (
                        <MarkdownContent content={streamingReply} />
                      ) : (
                        <div className="text-sm text-malt-400 italic">
                          Checking your recipes, inventory, and recipe library…
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </>
            )}

            {errorMsg && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Message Composer */}
          <div className="p-3 sm:p-4 border-t border-malt-800 bg-malt-950/60 shrink-0">
            <div className="flex items-end gap-2.5">
              <textarea
                ref={textareaRef}
                rows={2}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={streaming || status?.available === false}
                placeholder="Ask Carson about a recipe, ingredient substitutes, hop swaps, or what to brew next…"
                className="flex-1 resize-none bg-malt-900 border border-malt-700 focus:border-amber-500/60 focus:outline-none rounded-xl px-3.5 py-2.5 text-sm text-malt-100 placeholder:text-malt-500 disabled:opacity-50"
              />
              {streaming ? (
                <button
                  type="button"
                  onClick={handleStop}
                  className="h-12 px-4 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 text-rose-200 font-semibold text-sm flex items-center gap-2 shrink-0 cursor-pointer"
                >
                  <Square className="w-4 h-4 fill-current" />
                  Stop
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => handleSend()}
                  disabled={!input.trim() || status?.available === false}
                  className="h-12 px-4 sm:px-5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-malt-950 font-semibold text-sm flex items-center gap-2 shrink-0 transition-colors cursor-pointer"
                >
                  <Send className="w-4 h-4" />
                  <span className="hidden sm:inline">Ask</span>
                </button>
              )}
            </div>
            <div className="mt-1.5 flex items-center justify-between text-[11px] text-malt-500">
              <span>Enter to send · Shift+Enter for new line</span>
              <span>Read-only · Powered by Antigravity</span>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
