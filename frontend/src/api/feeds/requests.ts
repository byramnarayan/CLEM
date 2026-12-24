import { get, post } from "@/api/core/client";
import type { BankFileAnswer, FeedsView, UploadAnswer } from "./types";

interface UploadChoices { kind: string; number_format: string }

const upload = (step: "check" | "load", file: File, choices: UploadChoices) =>
  post<UploadAnswer>(`/uploads/${step}?${new URLSearchParams({ ...choices, name: file.name })}`, file);

export const feedsApi = {
  view: () => get<FeedsView>("/feeds"),
  sendBankFile: (file: { format: string; source: string; text: string }) => post<BankFileAnswer>("/bank-files", file),
  /** Checks every row. Nothing is saved. */
  checkUpload: (file: File, choices: UploadChoices) => upload("check", file, choices),
  loadUpload: (file: File, choices: UploadChoices) => upload("load", file, choices),
  /** An address for a download link. */
  sampleUrl: (kind: string, ending: "csv" | "xlsx") => `/api/uploads/samples/${kind}.${ending}`,
};
