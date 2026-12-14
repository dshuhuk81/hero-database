// Verdict block of a guide: the site's own rating and investment advice for one hero, copied from the central
// rating data. Nothing is written or judged here; missing data stays missing (null), never a guess.
import { calculateOverall } from "../../src/data/ratings/ratingSystem.js";

const count = (value) => {
  const n = Number(value);
  return Number.isInteger(n) && n >= 0 ? n : 0;
};

// rating: the hero's entry in hero-ratings.json (or null), invest: its entry in invest.json (or null).
export function buildVerdict({ rating = null, invest = null } = {}) {
  const overall = rating ? calculateOverall(rating) : null;
  const hasRating = Boolean(overall?.tier);
  if (!hasRating && !invest) return null;
  return {
    source: "src/data/ratings",
    rating: hasRating ? {
      overall: overall.tier,
      provisional: !overall.complete,
      rated: overall.ratedFields,
      total: overall.totalFields,
      ...(overall.adjustment ? { adjustment: overall.adjustment, reason: overall.reason } : {}),
    } : null,
    invest: invest ? { relicMin: count(invest.relicMin), relicRec: count(invest.relicRec), throne: count(invest.throne) } : null,
  };
}
