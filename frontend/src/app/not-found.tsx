import Link from "next/link";

export default function NotFound() {
  return (
    <main className="stack">
      <h1>This page does not exist</h1>
      <p><Link href="/">Go to all cases</Link></p>
    </main>
  );
}
