import { readFileSync } from "node:fs";

const oneLine = (value) => String(value).replace(/\s+/g, " ").trim();

export function formatReview({ verdict, cost, findings = [], dispositions = [] }) {
  if (dispositions.length !== findings.length) throw new Error("Each finding needs a disposition.");
  const rows = findings.map((finding, index) => {
    const { status, reason } = dispositions[index];
    if (!["fixed", "rejected"].includes(status) || typeof reason !== "string" || !reason.trim()) {
      throw new Error(`Finding ${index + 1} needs fixed or rejected and a reason.`);
    }
    return `- ${oneLine(finding.file)}:${finding.line} — ${oneLine(finding.summary)} — ${status}: ${oneLine(reason)}`;
  });
  return ["## Outside review", "", oneLine(verdict), ...(cost ? [oneLine(cost)] : []), ...rows].join("\n");
}

if (process.argv[2] === "--stdin") console.log(formatReview(JSON.parse(readFileSync(0, "utf8"))));
