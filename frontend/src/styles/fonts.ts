import localFont from "next/font/local";

/** Fonts are files in this folder, so CLEM needs no outside font service. Both use the SIL Open Font License. */
const text = localFont({ src: "./fonts/commissioner-latin.woff2", weight: "100 900", variable: "--font-commissioner", display: "swap" });

/** Only the letters the first file does not have, such as the rupee sign. Loaded when a page needs one. */
const textMore = localFont({
  src: "./fonts/commissioner-latin-ext.woff2", weight: "100 900", variable: "--font-commissioner-more", display: "swap",
  preload: false, adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+0100-02BA, U+1E00-1E9F, U+1EF2-1EFF, U+20A0-20AB, U+20AD-20C0" }],
});

const mono = localFont({ src: "./fonts/geist-mono-latin.woff2", weight: "100 900", variable: "--font-geist-mono", display: "swap", adjustFontFallback: false });

export const fontClasses = `${text.variable} ${textMore.variable} ${mono.variable}`;
