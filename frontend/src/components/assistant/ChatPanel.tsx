"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Send, Trash2, FlaskConical, AlertCircle } from "lucide-react";
import type { AssistantConversationInfo, ChatMessageData } from "@/lib/types";
import { ChatMessage } from "./ChatMessage";
import { SuggestedQuestions } from "./SuggestedQuestions";
import { useLanguage } from "@/components/layout/AppLayout";

interface ChatPanelProps {
  documentId: string;
  analysisId?: string | null;
  isMock: boolean;
  listConversations: (documentId: string) => Promise<AssistantConversationInfo[]>;
  createConversation: (
    documentId: string,
    analysisId?: string | null,
    language?: string,
  ) => Promise<AssistantConversationInfo>;
  getConversation: (
    conversationId: string,
  ) => Promise<{ conversation: AssistantConversationInfo; messages: ChatMessageData[] }>;
  sendMessage: (
    conversationId: string,
    content: string,
    language?: string,
  ) => Promise<{ userMessage: ChatMessageData; assistantMessage: ChatMessageData }>;
  deleteConversation: (conversationId: string) => Promise<void>;
}

export function ChatPanel({
  documentId,
  analysisId,
  isMock,
  listConversations,
  createConversation,
  getConversation,
  sendMessage,
  deleteConversation,
}: ChatPanelProps) {
  const language = useLanguage();
  const [messages, setMessages] = useState<ChatMessageData[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [initialSuggestions, setInitialSuggestions] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const initRun = useRef(0);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, loading]);

  const openConversation = useCallback(async () => {
    const run = ++initRun.current;
    setInitializing(true);
    setError(null);
    try {
      const existing = await listConversations(documentId);
      if (run !== initRun.current) return;
      if (existing.length > 0) {
        const detail = await getConversation(existing[0].id);
        if (run !== initRun.current) return;
        setConversationId(detail.conversation.id);
        setInitialSuggestions(detail.conversation.initialSuggestions ?? []);
        setMessages(detail.messages);
      } else {
        const conv = await createConversation(documentId, analysisId, language);
        if (run !== initRun.current) return;
        setConversationId(conv.id);
        setInitialSuggestions(conv.initialSuggestions ?? []);
        setMessages([]);
      }
    } catch {
      if (run === initRun.current) {
        setError(
          "The assistant conversation could not be loaded. You can still type a question below.",
        );
      }
    } finally {
      if (run === initRun.current) setInitializing(false);
    }
  }, [documentId, analysisId, listConversations, createConversation, getConversation]);

  useEffect(() => {
    void openConversation();
  }, [openConversation]);

  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");
  const suggestions =
    lastAssistant?.followUps && lastAssistant.followUps.length > 0
      ? lastAssistant.followUps
      : initialSuggestions;

  const ensureConversation = async (): Promise<string> => {
    if (conversationId) return conversationId;
    const conv = await createConversation(documentId, analysisId, language);
    setConversationId(conv.id);
    setInitialSuggestions(conv.initialSuggestions ?? []);
    return conv.id;
  };

  const send = async (rawQuestion: string) => {
    const question = rawQuestion.trim();
    if (!question || loading) return;
    setError(null);
    setInput("");
    setMessages((prev) => [
      ...prev,
      { id: `user-temp-${Date.now()}`, role: "user", content: question },
    ]);
    setLoading(true);
    try {
      const cid = await ensureConversation();
      const { userMessage, assistantMessage } = await sendMessage(cid, question, language);
      setMessages((prev) => {
        const withoutTemp = prev.filter((m) => !m.id.startsWith("user-temp-"));
        return [...withoutTemp, userMessage, assistantMessage];
      });
    } catch {
      setError("The assistant could not answer right now. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const clearConversation = async () => {
    if (loading) return;
    setError(null);
    setMessages([]);
    setInitialSuggestions([]);
    const oldId = conversationId;
    setConversationId(null);
    try {
      if (oldId) await deleteConversation(oldId);
      const conv = await createConversation(documentId, analysisId, language);
      setConversationId(conv.id);
      setInitialSuggestions(conv.initialSuggestions ?? []);
    } catch {
      setError("The conversation could not be cleared. Please try again.");
    }
  };

  return (
    <section className="card assistant-card" aria-labelledby="assistant-heading">
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10, flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 220 }}>
          <h2 id="assistant-heading" className="section-title" style={{ marginTop: 0 }}>
            Have a question about this policy?
          </h2>
          <p className="section-desc" style={{ marginBottom: 0 }}>
            Answers come only from this uploaded document and cite their evidence.
          </p>
        </div>
        {(messages.length > 0 || conversationId) && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void clearConversation()}
            disabled={loading || initializing}
          >
            <Trash2 size={15} aria-hidden="true" /> Clear conversation
          </button>
        )}
      </div>

      {isMock && (
        <div className="notice" role="note" style={{ marginTop: 14, marginBottom: 0 }}>
          <FlaskConical size={17} aria-hidden="true" style={{ flex: "none", marginTop: 2 }} />
          <span>
            <strong>Development mode:</strong> responses come from a labelled mock service
            and the sample document — no real document is connected in this build.
          </span>
        </div>
      )}

      <SuggestedQuestions onSelect={send} disabled={loading} questions={suggestions} />

      <div className="chat-messages" ref={listRef} aria-live="polite" aria-label="Conversation">
        {initializing && (
          <p style={{ color: "var(--text-secondary)", textAlign: "center", margin: "18px 0" }} role="status">
            <span className="spinner" aria-hidden="true" /> Loading conversation…
          </p>
        )}
        {!initializing && messages.length === 0 && !loading && (
          <p style={{ color: "var(--text-secondary)", textAlign: "center", margin: "18px 0" }}>
            No questions yet. Type below or pick a suggestion above.
          </p>
        )}
        {messages.map((m) => (
          <ChatMessage key={m.id} message={m} documentId={documentId} />
        ))}
        {loading && (
          <div className="chat-row assistant" role="status">
            <div className="chat-bubble" style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <span className="spinner" aria-hidden="true" /> Thinking…
            </div>
          </div>
        )}
      </div>

      {error && (
        <p className="field-error" role="alert" style={{ marginBottom: 12 }}>
          <AlertCircle size={16} aria-hidden="true" /> {error}
        </p>
      )}

      <form
        className="chat-form"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        <label htmlFor="assistant-input" className="sr-only">
          Ask a question about this policy
        </label>
        <input
          id="assistant-input"
          className="input"
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask anything about your insurance policy..."
          disabled={loading}
          autoComplete="off"
        />
        <button type="submit" className="btn btn-primary" style={{ width: "auto" }} disabled={loading || !input.trim()}>
          <Send size={17} aria-hidden="true" /> Ask
        </button>
      </form>

      <p style={{ margin: "10px 0 0", fontSize: "0.8rem", color: "var(--text-secondary)" }}>
        Answers are based only on the uploaded policy wording. They are not insurance advice
        and never predict whether a claim will be approved.
      </p>
    </section>
  );
}
