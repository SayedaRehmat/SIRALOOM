import { errorText } from "./server-text";

export type SettingsFinding = { code: string; severity: "ERROR" | "WARNING" | "INFO"; where: string; message: string; action: string };

/** Problems the saved setting causes together with everything else installed and configured, one per line. */
export function settingsProblems(result: { settings_findings?: SettingsFinding[] } | null | undefined): string {
  return (result?.settings_findings ?? [])
    .filter((item) => item.severity !== "INFO")
    .map((item) => `${item.where}: ${errorText(item.message)} ${errorText(item.action)}`.trim())
    .join("\n");
}

/** The usual "saved" text, followed by those problems when there are any. */
export function savedMessage(saved: string, result: { settings_findings?: SettingsFinding[] } | null | undefined): string {
  const problems = settingsProblems(result);
  return problems ? `${saved}\n${problems}` : saved;
}
