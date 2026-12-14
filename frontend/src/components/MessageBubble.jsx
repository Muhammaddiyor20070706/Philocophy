function formatTimestamp(isoString) {
  if (!isoString) return '';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export default function MessageBubble({ role, content, createdAt, isPending = false }) {
  const isUser = role === 'user';

  return (
    <div
      className={`flex w-full gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
      data-role={role}
    >
      {!isUser && (
        <div
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-amber-200 bg-amber-100 text-xs font-semibold text-amber-900 shadow-sm"
          aria-hidden="true"
        >
          Φ
        </div>
      )}

      <div
        className={`flex max-w-[82%] flex-col gap-1 sm:max-w-[75%] ${
          isUser ? 'items-end' : 'items-start'
        }`}
      >
        <div className="flex items-center gap-2 px-1 text-xs text-stone-500">
          <span className="font-medium text-stone-700">{isUser ? 'You' : 'Sophia'}</span>
          {createdAt && <span>{formatTimestamp(createdAt)}</span>}
        </div>

        <div
          className={`rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
            isUser
              ? 'rounded-tr-sm bg-stone-900 text-stone-50'
              : 'rounded-tl-sm border border-stone-200 bg-white text-stone-800'
          } ${isPending ? 'opacity-90' : ''}`}
        >
          <p className="whitespace-pre-wrap break-words">{content}</p>
        </div>
      </div>

      {isUser && (
        <div
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-stone-800 text-xs font-semibold text-stone-100 shadow-sm"
          aria-hidden="true"
        >
          You
        </div>
      )}
    </div>
  );
}
