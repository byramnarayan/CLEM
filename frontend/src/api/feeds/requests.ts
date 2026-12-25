import { get, post } from "@/api/core/client";
import type { BankFileAnswer, EntryAnswer, EntryDetail, EntryPage, FeedsView, LoadedFile, StatementsView, UploadAnswer, WaitingRows } from "./types";

interface UploadChoices { kind: string; number_format: string }

const upload = (step: "check" | "load", file: File, choices: UploadChoices) =>
  post<UploadAnswer>(`/uploads/${step}?${new URLSearchParams({ ...choices, name: file.name })}`, file);

export const feedsApi = {
  view: () => get<FeedsView>("/feeds"),
  sendBankFile: (file: { format: string; source: string; text: string }) => post<BankFileAnswer>("/bank-files?details=true", file),
  entries: (filters: string) => get<EntryPage>(`/entries?${filters}`),
  entry: (id: number) => get<EntryDetail>(`/entries/${id}`),
  answerEntry: (id: number, answer: EntryAnswer) => post<EntryDetail>(`/entries/${id}/answer`, answer),
  statements: () => get<StatementsView>("/statements"),
  answerStatement: (id: number, reason: string) => post<StatementsView>(`/statements/${id}/answer`, { reason }),
  /** Checks every row. Nothing is saved. */
  checkUpload: (file: File, choices: UploadChoices) => upload("check", file, choices),
  loadUpload: (file: File, choices: UploadChoices) => upload("load", file, choices),
  waiting: (filters: string) => get<WaitingRows>(`/uploads/quarantine?${filters}`),
  fixRow: (id: number, values: Record<string, string>) => post<UploadAnswer>(`/uploads/quarantine/${id}/fix`, { values }),
  dismissRows: (ids: number[], reason: string) => post<{ dismissed: number }>("/uploads/quarantine/dismiss", { ids, reason }),
  files: () => get<{ files: LoadedFile[] }>("/uploads/files"),
  packUrl: "/api/uploads/sample-pack",
  /** An address for a download link. */
  sampleUrl: (kind: string, ending: "csv" | "xlsx") => `/api/uploads/samples/${kind}.${ending}`,
};
