/** An answer from the backend that is not a success. `message` is safe to show to the person. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code: string) {
    super(message);
    this.name = "ApiError";
  }
}
