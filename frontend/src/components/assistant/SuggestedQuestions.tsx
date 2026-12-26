interface SuggestedQuestionsProps {
  onSelect: (question: string) => void;
  disabled?: boolean;
  /** Policy-specific suggestions from the backend (Step 8). When omitted,
   *  the generic development-mode defaults are shown. */
  questions?: string[];
}

export const SUGGESTED_QUESTIONS = [
  "What does this policy cover?",
  "Explain the exclusions",
  "What are the waiting periods?",
  "Why is this listed as a disadvantage?",
  "Explain this in simple language",
];

export function SuggestedQuestions({ onSelect, disabled, questions }: SuggestedQuestionsProps) {
  const list = questions && questions.length > 0 ? questions : SUGGESTED_QUESTIONS;
  return (
    <div>
      <p style={{ margin: "0 0 4px", fontWeight: 600, fontSize: "0.92rem" }}>Try asking:</p>
      <div className="suggestion-chips">
        {list.map((q) => (
          <button
            key={q}
            type="button"
            className="chip"
            disabled={disabled}
            onClick={() => onSelect(q)}
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
