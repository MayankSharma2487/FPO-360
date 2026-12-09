export type DraftAttempt = {
  begin(existingDraftId?: number | null): void;
  keyFor(payloadSignature: string): string;
  created(id: number): void;
  createFailed(status?: number): void;
  readonly draftId: number | null;
};
export function isDefinitiveRejection(status: unknown): boolean;
export function createDraftAttempt(generateKey: () => string): DraftAttempt;
