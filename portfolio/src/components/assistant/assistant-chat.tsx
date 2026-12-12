"use client";

import {
  ArrowUp,
  Bot,
  Check,
  ExternalLink,
  Loader2,
  RotateCcw,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  User,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { consumeChatStream } from "@/lib/api/sse";
import type { AiStatus, RagCitation } from "@/lib/api/types";
import { cn } from "@/lib/utils";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  error?: boolean;
  citations?: RagCitation[];
  abstained?: boolean;
  traceId?: string;
}

function FeedbackControls({
  traceId,
  conversationId,
}: {
  traceId?: string;
  conversationId: string;
}) {
  const [sent, setSent] = useState<"up" | "down" | null>(null);
  const [pending, setPending] = useState(false);

  const submit = async (rating: number) => {
    if (sent || pending) return;
    setPending(true);
    try {
      const response = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating, traceId, conversationId }),
      });
      if (response.ok) setSent(rating >= 4 ? "up" : "down");
    } catch {
      // Feedback is best-effort; a failure must not disturb the answer.
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="mt-3 flex items-center gap-2 border-t border-line/70 pt-2">
      <span className="font-mono text-[0.5rem] uppercase tracking-[0.12em] text-muted">
        Helpful?
      </span>
      {sent ? (
        <span className="inline-flex items-center gap-1 font-mono text-[0.55rem] text-signal">
          <Check className="size-3" aria-hidden="true" />
          Thanks for the feedback
        </span>
      ) : (
        <>
          <button
            type="button"
            aria-label="Mark this answer helpful"
            disabled={pending}
            onClick={() => void submit(5)}
            className="rounded border border-line p-1 text-muted transition-colors hover:border-signal/40 hover:text-signal disabled:opacity-50"
          >
            <ThumbsUp className="size-3" aria-hidden="true" />
          </button>
          <button
            type="button"
            aria-label="Mark this answer unhelpful"
            disabled={pending}
            onClick={() => void submit(2)}
            className="rounded border border-line p-1 text-muted transition-colors hover:border-ember/40 hover:text-ember disabled:opacity-50"
          >
            <ThumbsDown className="size-3" aria-hidden="true" />
          </button>
        </>
      )}
    </div>
  );
}

function createId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function InlineText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return (
    <>
      {parts.map((part, index) => {
        if (part.startsWith("**") && part.endsWith("**")) {
          return (
            <strong key={index} className="font-semibold text-paper">
              {part.slice(2, -2)}
            </strong>
          );
        }
        if (part.startsWith("`") && part.endsWith("`")) {
          return (
            <code
              key={index}
              className="rounded bg-white/[0.07] px-1.5 py-0.5 font-mono text-[0.8em] text-signal"
            >
              {part.slice(1, -1)}
            </code>
          );
        }
        return <span key={index}>{part}</span>;
      })}
    </>
  );
}

function MessageText({ content }: { content: string }) {
  const blocks = content.split(/```/);

  return (
    <div className="space-y-3">
      {blocks.map((block, blockIndex) => {
        if (blockIndex % 2 === 1) {
          const [firstLine, ...rest] = block.split("\n");
          const language =
            firstLine && /^[a-z0-9+#-]+$/i.test(firstLine.trim())
              ? firstLine.trim()
              : null;
          const code = language ? rest.join("\n") : block;

          return (
            <div
              key={blockIndex}
              className="overflow-hidden rounded-lg border border-line bg-black/40"
            >
              {language ? (
                <div className="border-b border-line px-3 py-1.5 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-muted">
                  {language}
                </div>
              ) : null}
              <pre className="overflow-x-auto p-3 font-mono text-[0.6875rem] leading-6 text-paper-dim">
                <code>{code.trim()}</code>
              </pre>
            </div>
          );
        }

        const paragraphs = block.trim().split(/\n{2,}/).filter(Boolean);
        return paragraphs.map((paragraph, index) => {
          const lines = paragraph.split("\n");
          const isList = lines.every((line) => /^[-*]\s/.test(line));

          if (isList) {
            return (
              <ul key={`${blockIndex}-${index}`} className="space-y-1.5">
                {lines.map((line) => (
                  <li key={line} className="flex items-start gap-2">
                    <span className="mt-2 size-1 shrink-0 rounded-full bg-signal/60" />
                    <span>
                      <InlineText text={line.replace(/^[-*]\s/, "")} />
                    </span>
                  </li>
                ))}
              </ul>
            );
          }

          return (
            <p key={`${blockIndex}-${index}`} className="whitespace-pre-wrap">
              <InlineText text={paragraph} />
            </p>
          );
        });
      })}
    </div>
  );
}

function CitationList({ citations }: { citations: RagCitation[] }) {
  if (citations.length === 0) return null;

  return (
    <ol className="mt-3 space-y-1.5 border-t border-line/70 pt-3">
      {citations.map((citation) => (
        <li
          key={`${citation.index}-${citation.chunkId}`}
          className="flex items-start gap-2 text-[0.625rem] leading-5 text-muted"
        >
          <span className="mt-px shrink-0 rounded border border-signal/25 bg-signal/[0.08] px-1 font-mono text-[0.5rem] text-signal">
            [{citation.index}]
          </span>
          {citation.uri ? (
            <a
              href={citation.uri}
              target="_blank"
              rel="noreferrer noopener"
              className="group inline-flex min-w-0 items-start gap-1 text-paper-dim underline decoration-line decoration-1 underline-offset-2 transition-colors hover:text-paper"
            >
              <span className="truncate">{citation.documentTitle}</span>
              <ExternalLink
                className="mt-0.5 size-2.5 shrink-0 opacity-60 group-hover:opacity-100"
                aria-hidden="true"
              />
            </a>
          ) : (
            <span className="truncate text-paper-dim">{citation.documentTitle}</span>
          )}
          <span className="ml-auto shrink-0 font-mono text-[0.5rem] uppercase tracking-[0.08em] text-muted/70">
            {citation.sourceLabel}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function AssistantChat({
  status,
  suggestions,
}: {
  status: AiStatus;
  suggestions: string[];
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState(createId);
  const reduceMotion = useReducedMotion();
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) {
      node.scrollTo({ top: node.scrollHeight, behavior: "smooth" });
    }
  }, [messages]);

  useEffect(() => {
    return () => abortRef.current?.abort();
  }, []);

  const send = async (raw: string) => {
    const content = raw.trim();
    if (!content || streaming) return;

    setError(null);
    setInput("");
    const userMessage: Message = {
      id: createId(),
      role: "user",
      content,
    };
    const assistantId = createId();
    const history = [...messages, userMessage].filter(
      (message) => !message.error,
    );
    setMessages((current) => [
      ...current,
      userMessage,
      { id: assistantId, role: "assistant", content: "" },
    ]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversationId,
          messages: history.slice(-12).map((message) => ({
            role: message.role,
            content: message.content,
          })),
        }),
        signal: controller.signal,
      });

      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as {
          error?: string;
        } | null;
        throw new Error(
          body?.error ?? `The assistant returned HTTP ${response.status}.`,
        );
      }

      const traceId = response.headers.get("X-Trace-Id") ?? undefined;
      if (traceId) {
        setMessages((current) =>
          current.map((message) =>
            message.id === assistantId ? { ...message, traceId } : message,
          ),
        );
      }

      await consumeChatStream(response, (event) => {
        if (event.type === "delta" && event.text) {
          const text = event.text;
          setMessages((current) =>
            current.map((message) =>
              message.id === assistantId
                ? { ...message, content: message.content + text }
                : message,
            ),
          );
        }

        if (event.type === "citations") {
          const citations = event.citations;
          setMessages((current) =>
            current.map((message) =>
              message.id === assistantId ? { ...message, citations } : message,
            ),
          );
        }

        if (event.type === "abstained") {
          setMessages((current) =>
            current.map((message) =>
              message.id === assistantId
                ? { ...message, abstained: true }
                : message,
            ),
          );
        }

        if (event.type === "error") {
          throw new Error(event.message || "The model stream failed.");
        }
      });

      setMessages((current) =>
        current.map((message) =>
          message.id === assistantId && !message.content
            ? {
                ...message,
                content:
                  "The model returned an empty response. Check the provider configuration and try again.",
                error: true,
              }
            : message,
        ),
      );
    } catch (caught) {
      if (controller.signal.aborted) {
        setMessages((current) =>
          current.map((message) =>
            message.id === assistantId && !message.content
              ? { ...message, content: "Stopped.", error: true }
              : message,
          ),
        );
      } else {
        const message =
          caught instanceof Error ? caught.message : "Something went wrong.";
        setError(message);
        setMessages((current) =>
          current.map((item) =>
            item.id === assistantId
              ? {
                  ...item,
                  content:
                    item.content ||
                    "I could not complete that response. The provider error is shown below.",
                  error: true,
                }
              : item,
          ),
        );
      }
    } finally {
      abortRef.current = null;
      setStreaming(false);
    }
  };

  const stop = () => {
    abortRef.current?.abort();
  };

  const reset = () => {
    abortRef.current?.abort();
    setMessages([]);
    setError(null);
    setInput("");
    setConversationId(createId());
    textareaRef.current?.focus();
  };

  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-ink-card/55">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 md:px-5">
        <div className="flex items-center gap-3">
          <span className="relative grid size-8 place-items-center rounded-full border border-signal/30 bg-signal/[0.08] text-signal">
            <Sparkles className="size-3.5" aria-hidden="true" />
            <span className="absolute -right-0.5 -top-0.5 size-1.5 rounded-full bg-signal" />
          </span>
          <div>
            <p className="text-xs font-medium text-paper">Portfolio assistant</p>
            <p className="font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted">
              {status.reachable
                ? `${status.provider} / ${status.model}`
                : "backend offline"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="hidden items-center gap-2 rounded-full border border-line px-2.5 py-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted sm:inline-flex">
            <span
              className={cn(
                "size-1.5 rounded-full",
                status.reachable
                  ? status.isLocal
                    ? "bg-signal"
                    : "bg-electric"
                  : "bg-ember",
              )}
            />
            {status.reachable
              ? status.isLocal
                ? "Local inference"
                : "Hosted provider"
              : "Backend offline"}
          </span>
          <button
            type="button"
            onClick={reset}
            disabled={messages.length === 0 && !streaming}
            className="grid size-8 place-items-center rounded-full border border-line text-muted transition-colors hover:text-paper disabled:opacity-30"
            aria-label="Clear conversation"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div
        ref={scrollRef}
        className="h-[min(58vh,34rem)] min-h-80 overflow-y-auto px-4 py-5 md:px-6"
        aria-live="polite"
        aria-label="Conversation"
      >
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <motion.div
              initial={reduceMotion ? false : { opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.5 }}
              className="relative grid size-16 place-items-center rounded-2xl border border-line bg-white/[0.025]"
            >
              <Bot className="size-7 text-signal" aria-hidden="true" />
              <span className="absolute inset-0 rounded-2xl border border-signal/20" />
            </motion.div>
            <h3 className="mt-5 text-lg font-semibold tracking-[-0.02em] text-paper">
              Ask about the work.
            </h3>
            <p className="mt-2 max-w-md text-xs leading-6 text-muted">
              This assistant answers from the portfolio content: projects,
              trade-offs, skills, and experience. It will say when something is
              not covered.
            </p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {suggestions.slice(0, 3).map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => send(suggestion)}
                  className="rounded-full border border-line bg-white/[0.02] px-3 py-2 text-left text-[0.6875rem] text-paper-dim transition-colors hover:border-signal/30 hover:text-paper"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <AnimatePresence initial={false}>
              {messages.map((message) => (
                <motion.div
                  key={message.id}
                  initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3 }}
                  className={cn(
                    "flex gap-3",
                    message.role === "user" && "justify-end",
                  )}
                >
                  {message.role === "assistant" ? (
                    <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full border border-signal/25 bg-signal/[0.06] text-signal">
                      <Bot className="size-3.5" aria-hidden="true" />
                    </span>
                  ) : null}

                  <div
                    className={cn(
                      "max-w-[85%] rounded-xl px-4 py-3 text-[0.8125rem] leading-6",
                      message.role === "user"
                        ? "rounded-br-sm bg-signal text-ink"
                        : message.error
                          ? "rounded-bl-sm border border-ember/30 bg-ember/[0.06] text-paper-dim"
                          : "rounded-bl-sm border border-line bg-white/[0.025] text-paper-dim",
                    )}
                  >
                    {message.content ? (
                      <>
                        <MessageText content={message.content} />
                        {message.abstained ? (
                          <p className="mt-2 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted/80">
                            No supporting evidence · abstained
                          </p>
                        ) : null}
                        {message.role === "assistant" &&
                        message.citations &&
                        message.citations.length > 0 ? (
                          <CitationList citations={message.citations} />
                        ) : null}
                        {message.role === "assistant" && !message.error ? (
                          <FeedbackControls
                            traceId={message.traceId}
                            conversationId={conversationId}
                          />
                        ) : null}
                      </>
                    ) : (
                      <span className="inline-flex items-center gap-2 text-muted">
                        <Loader2
                          className="size-3.5 animate-spin"
                          aria-hidden="true"
                        />
                        Thinking
                      </span>
                    )}
                  </div>

                  {message.role === "user" ? (
                    <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full border border-line bg-white/[0.03] text-paper-dim">
                      <User className="size-3.5" aria-hidden="true" />
                    </span>
                  ) : null}
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        )}
      </div>

      {error ? (
        <div
          role="alert"
          className="mx-4 mb-3 rounded-lg border border-ember/30 bg-ember/[0.06] px-3 py-2.5 text-[0.6875rem] leading-5 text-ember md:mx-6"
        >
          {error}
          <span className="mt-1 block text-muted">
            Check the AI backend and its provider configuration in the
            operations console. The browser only talks to this site.
          </span>
        </div>
      ) : null}

      <div className="border-t border-line p-3 md:p-4">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void send(input);
          }}
          className="flex items-end gap-2 rounded-xl border border-line bg-ink/60 p-2 focus-within:border-line-strong"
        >
          <label htmlFor="assistant-input" className="sr-only">
            Ask the portfolio assistant
          </label>
          <textarea
            ref={textareaRef}
            id="assistant-input"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send(input);
              }
            }}
            rows={1}
            maxLength={4_000}
            placeholder="Ask about the CRM SQL Copilot, evaluation, or MCP..."
            className="max-h-32 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-[0.8125rem] leading-6 text-paper outline-none placeholder:text-muted/70"
          />
          {streaming ? (
            <button
              type="button"
              onClick={stop}
              className="grid size-10 shrink-0 place-items-center rounded-lg bg-white/[0.06] text-paper transition-colors hover:bg-white/[0.1]"
              aria-label="Stop response"
            >
              <Square className="size-3.5 fill-current" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="grid size-10 shrink-0 place-items-center rounded-lg bg-signal text-ink transition-all hover:bg-[#e5ff8f] disabled:cursor-not-allowed disabled:opacity-30"
              aria-label="Send message"
            >
              <ArrowUp className="size-4" aria-hidden="true" />
            </button>
          )}
        </form>
        <p className="mt-2 px-1 font-mono text-[0.5rem] uppercase tracking-[0.1em] text-muted/70">
          Enter to send · Shift+Enter for a new line · responses can be wrong
        </p>
      </div>
    </div>
  );
}
