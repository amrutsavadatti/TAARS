import React from "react";

/** Whether the prompt is due: after the 3rd answer, then every 6 answers. */
export function isBookingDue(answers: number) {
  return answers >= 3 && (answers - 3) % 6 === 0;
}

export function BookingPrompt({
  url,
  onBook,
  onSkip,
}: {
  url: string;
  onBook: () => void;
  onSkip: () => void;
}) {
  return (
    <div className="booking-prompt">
      <span>Book a quick video chat</span>
      <a href={url} target="_blank" rel="noopener noreferrer" onClick={onBook}>
        Book
      </a>
      <button type="button" onClick={onSkip}>
        Skip
      </button>
    </div>
  );
}
