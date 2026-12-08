import { amount, estimate } from "./rules.mjs";

export function missingForVisit(p, v) {
  const k = ["covered", "full", "private"].filter(key => amount(v[key]) === null);
  if (!v.visit) k.unshift("visit");
  if (v.visit === "통원" && p !== 0 && !v.hospital) k.push("hospital");
  if (v.visit === "통원" && p === 4 &&
      ((amount(v.covered) ?? 0) + (v.rx ? (amount(v.rxp) ?? 0) : 0) > 0) &&
      amount(v.fund) === null) k.push("fund");
  if (v.rx && amount(v.rxp) === null) k.push("rxp");
  if (v.rx && p === 4 && v.visit === "통원" && amount(v.rxf) === null) k.push("rxf");
  if (p === 0 && v.visit === "통원" && amount(v.deductible) === null) k.push("deductible");
  if (v.cap.trim() && amount(v.cap) === null) k.push("cap");
  return k;
}

export function estimateVisit(p, v, eligible = 0) {
  const missing = missingForVisit(p, v);
  if (missing.length) return { missing };
  if ((v.visit === "입원" && p < 3) || (v.rx && (p < 3 || v.visit === "입원"))) return { unsupported: true };
  const a = k => amount(v[k]);
  const covered = a("covered") + (v.rx ? a("rxp") : 0);
  const fund = a("fund") === null ? null : a("fund") + (v.rx ? (a("rxf") ?? 0) : 0);
  const paid = covered + a("full") + a("private");
  const cap = a("cap") ?? paid;
  const payout = estimate(p, v.visit, v.hospital, covered, fund, eligible, cap, a("deductible"));
  return payout === null ? { unsupported: true } : { paid, payout };
}

export function summarizeVisits(p, visits, sharedCap = null) {
  let paid = 0, payout = 0, count = 0;
  const rows = visits.map(visit => {
    const result = estimateVisit(p, visit.values, visit.eligible);
    if (result.payout === undefined) return result;
    paid += result.paid;
    payout += result.payout;
    count++;
    return result;
  });
  if (sharedCap !== null) payout = Math.min(sharedCap, payout);
  return { paid, payout, count, rows };
}

export async function receiptDigest(file) {
  // No fallback based on a filename, size, or unsupported insecure browser context.
  if (!globalThis.crypto?.subtle) return null;
  const a = new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
  return Array.from(a, b => b.toString(16).padStart(2, "0")).join("");
}
