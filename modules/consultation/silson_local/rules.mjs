export const plans = ["1세대 정액공제형", "2세대 정액공제형", "3세대 선택형Ⅱ", "4세대", "5세대 비중증"];
export const hospitals = ["의원", "병원", "종합병원", "상급종합병원"];
export const fields = { covered: "급여 본인부담금", fund: "공단부담금", full: "급여 전액본인부담금", private: "비급여" };
export const limit = 1000000000;
export function amount(value) {
  if (typeof value !== "string" || !/^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(value.trim())) return null;
  const n = Number(value.replaceAll(",", ""));
  return Number.isSafeInteger(n) && n <= limit ? n : null;
}
const sum = (v) => v.reduce((a,b) => a+b,0);
export function extractReceipt(text) {
  const lines = text.normalize("NFKC").split("\n").map(x => x.trim());
  const normalized = lines.map(x => x.replace(/[ \t]/g, ""));
  const values = {};
  const matched = new Set();
  for (const [key, label] of Object.entries(fields)) {
    const re = new RegExp("^" + label.replaceAll(" ", "") + "[:：]?([0-9,]+)원?$");
    const hits = normalized.map(line => line.match(re)).filter(Boolean);
    values[key] = hits.length === 1 ? amount(hits[0][1]) : null;
    if (hits.length) matched.add(key);
  }
  const header = normalized.slice(0, 40).join("|");
  const hasOrderedColumns = /본인부담금[^]{0,80}공단부담금[^]{0,80}전액본인부담[^]{0,80}비급여/.test(header)
    // Some standardized receipts put 비급여 on the upper header row.
    || (/급여[^]{0,80}비급여/.test(header) && /본인부담금[^]{0,80}공단부담금[^]{0,80}전액본인부담/.test(header));
  if (hasOrderedColumns) {
    const candidates = lines.filter(x => /^합\s*계\s+/.test(x)).map(x => x.replace(/^합\s*계\s+/, "").split(/\s+/).map(amount))
      .filter(x => (x.length === 4 || x.length === 5) && x.every(n => n !== null));
    const totalRows=lines.filter(x=>/^합\s*계\s+/.test(x));
    if(totalRows.length && (totalRows.length!==1 || candidates.length!==1))
      values.conflict="합계란 숫자 또는 열 구성 확인 필요";
    if (candidates.length === 1) {
      const a = candidates[0];
      const parts = a.length === 4 ? a : a[0] === sum(a.slice(1)) ? a.slice(1) : null;
      if (!parts || Object.keys(fields).some((k,i)=>matched.has(k)&&values[k]!==parts[i])) {
        values.conflict = Object.entries(fields).flatMap(([k,label],i)=>
          parts && matched.has(k) && values[k]!==parts[i] ? [label+" "+values[k]+"원 / 합계란 "+parts[i]+"원 (차이 "+Math.abs(values[k]-parts[i])+"원)"] : []
        ).join(", ") || "총액과 항목 합계 불일치";
      }
      if (parts && Object.keys(fields).every((k, i) => !matched.has(k) || values[k] === parts[i])) {
        Object.keys(fields).forEach((k, i) => { if (!matched.has(k)) values[k] = parts[i]; });
      }
    }
  }
  const patientTotals=normalized.filter(line=>/^(?:환자부담총액|환자부담금합계)[:：]?/.test(line));
  if(patientTotals.length){
    const totals=patientTotals.map(line=>amount(line.replace(/^(?:환자부담총액|환자부담금합계)[:：]?/,"").replace(/원$/,"")));
    const parts=[values.covered,values.full,values.private];
    if(totals.some(n=>n===null)||new Set(totals).size!==1)values.conflict="환자 부담 합계란 판독 확인 필요";
    else if(parts.every(n=>n!==null)&&sum(parts)!==totals[0])
      values.conflict="인식 환자 부담 "+sum(parts)+"원 / 인쇄 합계 "+totals[0]+"원 (차이 "+Math.abs(sum(parts)-totals[0])+"원)";
  }
  const visits = new Set(), institutions = new Set();
  for (const x of normalized) {
    const kind = x.match(/^(?:(?:진료구분|입원통원구분|입원외래구분)[:：]?)?(입원|통원|외래)$/)?.[1];
    if (kind) visits.add(kind === "외래" ? "통원" : kind);
    const hospital = x.match(/^(?:(?:요양기관종별|기관종별|의료기관종류)[:：]?)(상급종합병원|종합병원|병원|의원)$/)?.[1];
    if (hospital) institutions.add(hospital);
  }
  values.visit = visits.size === 1 ? [...visits][0] : "";
  values.hospital = institutions.size === 1 ? [...institutions][0] : "";
  return values;
}
export function extractDetails(text) {
  const out = [];
  for (const line of text.normalize("NFKC").split("\n")) {
    const cells = line.trim().split(/\s{2,}|\t+/);
    if (cells.length < 2 || /합\s*계|소\s*계|조정\s*금액/.test(line)) continue;
    const name = cells.at(-2);
    const won = amount(cells.at(-1).replace(/원$/, ""));
    if (won === null || !/[가-힣A-Za-z]/.test(name)) continue;
    // Exact expense label only; ambiguous details remain unconfirmed.
    const excluded = /^(?:진단서발급(?:비용|수수료)?|사본발급(?:비용|수수료)?|제증명료)$/.test(name.replace(/\s/g, ""));
    out.push({name, won, classification: excluded ? "exclude" : "pending"});
  }
  return out;
}
const max = (a,b) => a > b ? a : b;
const min = (a,b) => a < b ? a : b;
export function estimate(plan, visit, hospital, covered, fund, noncovered, cap, deductible) {
  if (!Number.isInteger(plan) || !plans[plan] || !["입원", "통원"].includes(visit)) return null;
  const inpatient = visit === "입원";
  const idx = hospitals.indexOf(hospital);
  if (!inpatient && plan !== 0 && idx < 0) return null;
  if (![covered,noncovered,cap].every(v => Number.isSafeInteger(v) && v >= 0)) return null;
  if (!inpatient && plan === 0 && (!Number.isSafeInteger(deductible) || deductible < 0)) return null;
  if (!inpatient && plan === 4 && covered && (!Number.isSafeInteger(fund) || fund < 0)) return null;
  const [a,b,c] = [covered,noncovered,cap].map(BigInt);
  if (inpatient) {
    if (plan < 3) return null;
    return Number(min(c, (a * 8n + b * (plan === 3 ? 7n : 5n)) / 10n));
  }
  if (plan < 3) {
    let d = BigInt(plan === 0 ? deductible : [10000, 15000, 15000, 20000][idx]) * 10n;
    if (plan === 2) d = max(d, a + 2n * b);
    return Number(min(c, max(0n, 10n * (a + b) - d) / 10n));
  }
  // Preserve fractional parts until after summing both coverage buckets.
  const denominator = plan === 4 && a ? 10n * (a + BigInt(fund)) : 10n;
  const d = BigInt(idx >= 2 ? 20000 : 10000);
  let excess = max(d * denominator, a * denominator / 5n);
  if (plan === 4 && a) excess = max(excess, 10n * a * a);
  const reimbA = max(0n, a * denominator - excess);
  const reimbB = max(0n, b * denominator - max(
    BigInt(plan === 3 ? 30000 : 50000) * denominator,
    b * (plan === 3 ? 3n : 5n) * (denominator / 10n)));
  return Number(min(c, (reimbA + reimbB) / denominator));
}
