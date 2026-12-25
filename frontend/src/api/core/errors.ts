/** An answer from the backend that is not a success. `message` is safe to show to the person. */
export class ApiError extends Error {
  /** `remainingGap` is there when a decision was refused because the card is no longer the current one. */
  constructor(message: string, readonly status: number, readonly code: string, readonly remainingGap?: number,
    /** The mistakes in what a person typed, by column. */ readonly problems: { column: string; fix: string }[] = []) {
    super(message);
    this.name = "ApiError";
  }
}
