export type ProcurementDisplayUnit = 'KG' | 'QT' | 'MT';

export const PROCUREMENT_DISPLAY_UNITS: readonly {
  value: ProcurementDisplayUnit;
  label: string;
}[];

export function toKilograms(quantity: number, unit: ProcurementDisplayUnit): number;
export function formatProcurementQuantity(totalKilograms: number, unit: ProcurementDisplayUnit): string;
export function formatINRCurrency(value: number): string;
