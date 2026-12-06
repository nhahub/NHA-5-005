/**
 * VoiceDine Egyptian Pound (EGP) currency formatting helper.
 * Standardizes display across menu, orders, call simulator, and dashboard.
 */

export function formatEGP(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || isNaN(amount)) {
    return '0 جنيه';
  }
  const formatted =
    amount % 1 === 0
      ? amount.toLocaleString('en-US')
      : amount.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${formatted} جنيه`;
}

export function formatEGPShort(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || isNaN(amount)) {
    return '0 ج.م';
  }
  const formatted =
    amount % 1 === 0
      ? amount.toLocaleString('en-US')
      : amount.toFixed(2);
  return `${formatted} ج.م`;
}
