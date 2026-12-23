import type { ButtonHTMLAttributes } from "react";
import "./ui.css";

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  kind?: "main" | "plain" | "danger" | "link";
}

export function Button({ kind = "plain", type = "button", ...rest }: Props) {
  return <button type={type} className={`button button-${kind}`} {...rest} />;
}
