import { useEffect, useRef, useState } from 'react';
import {
  deleteConversation,
  fetchConversationDetail,
  fetchConversations,
  fetchHealth,
  sendChatMessage,
} from '../api/chatApi.js';
import MessageBubble from './MessageBubble.jsx';

const STARTER_PROMPTS = [
  'What does Marcus Aurelius mean by controlling only our own judgments?',
  'Can moral responsibility exist if determinism is true?',
  "How does Plato's Allegory of the Cave relate to modern media?",
  'What is the difference between happiness and eudaimonia in Aristotle?',
];

export default function Chat() {
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [error, setError] = useState('');
  const [health, setHealth] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);

  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    let active = true;

    async function loadInitialState() {
      try {
        const [healthData, convList] = await Promise.all([
          fetchHealth().catch(() => null),
          fetchConversations().catch(() => []),
        ]);
        if (!active) return;
        setHealth(healthData);
        setConversations(convList);
      } catch {
        // Initial health/history fetch errors are surfaced gracefully in UI badges.
      }
    }

    loadInitialState();
    return () => {
      active = false;
    };
  }, []);

  async function refreshConversations() {
    try {
      const list = await fetchConversations();
      setConversations(list);
    } catch {
      // Non-fatal sidebar refresh error.
    }
  }

  async function handleSelectConversation(conversationId) {
    if (isLoading || conversationId === activeConversationId) return;
    setError('');
    setIsLoadingHistory(true);
    try {
      const detail = await fetchConversationDetail(conversationId);
      setActiveConversationId(detail.id);
      setMessages(detail.messages || []);
    } catch (err) {
      setError(err.message || 'Unable to load conversation history.');
    } finally {
      setIsLoadingHistory(false);
    }
  }

  function handleNewConversation() {
    if (isLoading) return;
    setActiveConversationId(null);
    setMessages([]);
    setError('');
    textareaRef.current?.focus();
  }

  async function handleDeleteConversation(event, conversationId) {
    event.stopPropagation();
    if (isLoading) return;
    try {
      await deleteConversation(conversationId);
      setConversations((prev) => prev.filter((item) => item.id !== conversationId));
      if (activeConversationId === conversationId) {
        setActiveConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err.message || 'Failed to delete conversation.');
    }
  }

  async function submitMessage(rawText) {
    const trimmed = rawText.trim();
    if (!trimmed || isLoading) return;

    const previousMessages = messages;
    const optimisticUserMessage = {
      id: `pending-${Date.now()}`,
      role: 'user',
      content: trimmed,
      created_at: new Date().toISOString(),
      isPending: true,
    };

    setError('');
    setInput('');
    setMessages([...previousMessages, optimisticUserMessage]);
    setIsLoading(true);

    try {
      const data = await sendChatMessage({
        message: trimmed,
        conversationId: activeConversationId,
      });
      setActiveConversationId(data.conversation_id);
      setMessages(data.history);
      await refreshConversations();
    } catch (err) {
      setMessages(previousMessages);
      setInput(trimmed);
      setError(
        err.message || 'Failed to reach the backend. Ensure FastAPI and your local LLM server are running.'
      );
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    submitMessage(input);
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submitMessage(input);
    }
  }

  return (
    <div className="flex h-screen w-full overflow-hidden bg-stone-50 text-stone-900">
      {/* Conversation History Sidebar */}
      <aside
        className={`${
          sidebarOpen ? 'flex' : 'hidden'
        } w-72 shrink-0 flex-col border-r border-stone-200 bg-stone-100/80`}
      >
        <div className="flex items-center justify-between border-b border-stone-200 px-4 py-4">
          <div>
            <h2 className="text-sm font-semibold tracking-tight text-stone-900">Dialogues</h2>
            <p className="text-xs text-stone-500">Persisted locally in SQLite</p>
          </div>
          <button
            type="button"
            onClick={handleNewConversation}
            disabled={isLoading}
            className="rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-medium text-white shadow-sm transition hover:bg-stone-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            + New
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2">
          {conversations.length === 0 ? (
            <p className="px-3 py-6 text-center text-xs text-stone-500">
              No saved dialogues yet. Start a philosophical inquiry to save your history.
            </p>
          ) : (
            <ul className="space-y-1">
              {conversations.map((conv) => {
                const isActive = conv.id === activeConversationId;
                return (
                  <li key={conv.id}>
                    <div
                      role="button"
                      tabIndex={0}
                      onClick={() => handleSelectConversation(conv.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          handleSelectConversation(conv.id);
                        }
                      }}
                      className={`group flex cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-left transition ${
                        isActive
                          ? 'bg-white text-stone-900 shadow-sm ring-1 ring-stone-200'
                          : 'text-stone-700 hover:bg-stone-200/60'
                      }`}
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-medium">{conv.title}</p>
                        <p className="mt-0.5 text-[11px] text-stone-500">
                          {conv.message_count} {conv.message_count === 1 ? 'message' : 'messages'}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={(e) => handleDeleteConversation(e, conv.id)}
                        title="Delete conversation"
                        aria-label={`Delete ${conv.title}`}
                        className="rounded p-1 text-stone-400 opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                      >
                        <svg className="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor">
                          <path
                            fillRule="evenodd"
                            d="M8.75 1A2.75 2.75 0 006 3.75v.443c-.795.077-1.584.176-2.365.298a.75.75 0 10.23 1.482l.149-.022.841 10.518A2.75 2.75 0 007.596 19h4.807a2.75 2.75 0 002.742-2.53l.841-10.52.149.023a.75.75 0 00.23-1.482A41.03 41.03 0 0014 4.193V3.75A2.75 2.75 0 0011.25 1h-2.5zM10 4c.84 0 1.673.025 2.5.075V3.75c0-.69-.56-1.25-1.25-1.25h-2.5c-.69 0-1.25.56-1.25 1.25v.325C8.327 4.025 9.16 4 10 4zM8.58 7.72a.75.75 0 00-1.5.06l.3 7.5a.75.75 0 101.5-.06l-.3-7.5zm4.34.06a.75.75 0 10-1.5-.06l-.3 7.5a.75.75 0 101.5.06l.3-7.5z"
                            clipRule="evenodd"
                          />
                        </svg>
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </aside>

      {/* Main Chat Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="flex items-center justify-between border-b border-stone-200 bg-white/90 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen((open) => !open)}
              className="rounded-lg border border-stone-200 p-2 text-stone-600 transition hover:bg-stone-100"
              aria-label="Toggle conversation history"
              title="Toggle conversation history"
            >
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M4 6h16M4 12h16M4 18h16"
                />
              </svg>
            </button>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-amber-200 bg-amber-100 text-base font-semibold text-amber-900">
                Φ
              </div>
              <div>
                <h1 className="text-base font-semibold tracking-tight text-stone-900">
                  Sophia — Philosophy Mentor
                </h1>
                <p className="text-xs text-stone-500">
                  Socratic dialogue powered strictly by local AI
                </p>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                health?.reachable
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-amber-200 bg-amber-50 text-amber-800'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health?.reachable ? 'bg-emerald-500' : 'bg-amber-500'
                }`}
              />
              {health
                ? `${health.provider === 'canonical' ? 'Canonical' : 'Ollama'} ${
                    health.reachable ? '' : 'Offline '
                  }• ${health.model}`
                : 'Connecting…'}
            </span>
          </div>
        </header>

        {/* Scrollable Message Thread */}
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto flex max-w-3xl flex-col gap-5">
            {isLoadingHistory ? (
              <div className="flex items-center justify-center py-16 text-sm text-stone-500">
                Loading dialogue history…
              </div>
            ) : messages.length === 0 ? (
              <section className="my-8 rounded-2xl border border-stone-200 bg-white p-6 shadow-sm sm:p-8">
                <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-900 ring-1 ring-amber-200">
                  <span>Φ</span>
                  <span>Socratic Dialogue Mode</span>
                </div>
                <h2 className="text-xl font-semibold tracking-tight text-stone-900">
                  Begin a philosophical inquiry
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-stone-600">
                  Ask about ethics, epistemology, Stoicism, existentialism, logic, or the examined
                  life. Sophia responds locally through your configured local brain and preserves
                  your last 10 turns as active context while saving every exchange to SQLite.
                </p>

                <div className="mt-6 grid gap-2.5 sm:grid-cols-2">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => submitMessage(prompt)}
                      disabled={isLoading}
                      className="rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-left text-xs leading-relaxed text-stone-700 transition hover:border-amber-300 hover:bg-amber-50/50 hover:text-stone-900 disabled:opacity-50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </section>
            ) : (
              messages.map((msg) => (
                <MessageBubble
                  key={msg.id}
                  role={msg.role}
                  content={msg.content}
                  createdAt={msg.created_at}
                  isPending={Boolean(msg.isPending)}
                />
              ))
            )}

            {isLoading && (
              <div className="flex items-start gap-3" role="status" aria-live="polite">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-amber-200 bg-amber-100 text-xs font-semibold text-amber-900 shadow-sm">
                  Φ
                </div>
                <div className="flex items-center gap-2.5 rounded-2xl rounded-tl-sm border border-stone-200 bg-white px-4 py-3 text-sm text-stone-600 shadow-sm">
                  <svg
                    className="h-4 w-4 animate-spin text-amber-700"
                    viewBox="0 0 24 24"
                    fill="none"
                  >
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="4"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"
                    />
                  </svg>
                  <span>Sophia is thinking…</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </main>

        {/* Error Banner + Input Form */}
        <footer className="border-t border-stone-200 bg-white px-4 py-4 sm:px-6">
          <div className="mx-auto max-w-3xl">
            {error && (
              <div
                role="alert"
                className="mb-3 flex items-start justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
              >
                <span>{error}</span>
                <button
                  type="button"
                  onClick={() => setError('')}
                  className="font-medium text-red-700 hover:underline"
                >
                  Dismiss
                </button>
              </div>
            )}

            <form
              onSubmit={handleSubmit}
              className="flex items-end gap-3 rounded-2xl border border-stone-300 bg-stone-50 p-2 shadow-sm focus-within:border-stone-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-stone-200"
            >
              <textarea
                ref={textareaRef}
                rows={2}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask Sophia a philosophical question… (Enter to send, Shift+Enter for new line)"
                disabled={isLoading}
                className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-3 py-2 text-sm text-stone-900 placeholder-stone-400 focus:outline-none disabled:opacity-60"
              />
              <button
                type="submit"
                disabled={isLoading || !input.trim()}
                className="inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-xl bg-stone-900 px-4 text-sm font-medium text-white shadow-sm transition hover:bg-stone-800 disabled:cursor-not-allowed disabled:bg-stone-300"
              >
                {isLoading ? 'Thinking…' : 'Send'}
              </button>
            </form>
            <p className="mt-2 text-center text-[11px] text-stone-400">
              Context window sends the last 10 turns • Full history saved locally in SQLite
            </p>
          </div>
        </footer>
      </div>
    </div>
  );
}
