import data from "../data/artifactRefinement.json";

type Slot = keyof typeof data.pools;

self.onmessage = ({ data: request }: MessageEvent<{slot: Slot, selected: number[], locks: number}>) => {
  const {slot, selected, locks} = request;
  const ordered = data.pools[slot].filter(id => selected.includes(id));
  const locked = ordered.slice(0, locks);
  const target = ordered.slice(locks);
  const pool = data.pools[slot].filter(id => !locked.includes(id));
  const banned: number[] = data.bans[slot];
  const materials = data.mats.filter(m => !banned.includes(m.id));
  const vectors = materials.map(material => pool.map(id =>
    (material.w as Record<number, number>)[id] ?? -40));
  const wanted = pool.map(id => target.includes(id));
  const penalty = (weights: number[]) => weights.reduce((sum, w, index) =>
    sum + Math.max(0, wanted[index] ? 1 - w : w), 0);
  const steps = [-5, -3, -1, 1, 3, 5];
  let best: {counts: number[], weights: number[], total: number} | null = null;

  // Bounded randomized search, using the same limits as the community calculator.
  for (let attempt = 0; attempt < 400; attempt++) {
    const counts = materials.map(() => Math.floor(Math.random() * 7));
    let total = counts.reduce((a, b) => a + b, 0);
    let weights = pool.map((_, j) => counts.reduce((w, count, i) => w + count * vectors[i][j], 1000));
    let score = penalty(weights);
    for (let move = 0; move < 2500; move++) {
      if (score === 0) {
        if (!best || total < best.total) best = {counts: [...counts], weights, total};
        break;
      }
      const i = Math.floor(Math.random() * counts.length);
      const step = steps[Math.floor(Math.random() * steps.length)];
      const delta = Math.min(45, Math.max(0, counts[i] + step)) - counts[i];
      if (!delta || total + delta > 90) continue;
      const next = weights.map((w, j) => w + delta * vectors[i][j]);
      const nextScore = penalty(next);
      if (nextScore < score || Math.random() < 0.02) {
        counts[i] += delta;
        total += delta;
        weights = next;
        score = nextScore;
      }
    }
    if (best && best.total <= 35) break;
  }
  self.postMessage(best && {
    total: best.total,
    items: materials.map((m, i) => ({id: m.id, name: m.name, count: best!.counts[i]}))
      .filter(m => m.count).sort((a, b) => b.count - a.count),
    rows: pool.map((id, i) => ({id, weight: best!.weights[i], target: wanted[i]})),
  });
};
