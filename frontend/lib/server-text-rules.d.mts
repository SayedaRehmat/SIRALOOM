export type ServerTextRule = [RegExp, string];
export const SERVER_TEXT_RULES: ServerTextRule[];
export function translateWith(rules: ServerTextRule[], text: string, word?: (code: string) => string): string;
export function oneSpelling(text: string): string;
