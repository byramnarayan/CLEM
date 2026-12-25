/** Only the mistakes that can be seen here. The backend checks everything again. */
export function passwordProblem(password: string, again: string): string | null {
  if (password.length < 12) return "Use at least 12 characters.";
  return password === again ? null : "The two passwords are not the same.";
}
